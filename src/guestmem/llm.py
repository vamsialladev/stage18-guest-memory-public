"""The small model interface the agents use, and its two implementations.

    class ModelGateway(Protocol):
        def complete(self, system, messages, max_tokens, purpose) -> Completion

- `Stage12InProcess`: calls a copy of the Stage 12 gateway core (`aiplatform.service.Platform`, copied verbatim
  from stage12-ai-platform efd713d) in the same process: tenant auth result, quotas, a monthly budget reserved
  before every call, routing, a cost ledger in micro-dollars, traces with no prompt text.
- `HttpGateway`: calls any gateway that speaks Stage 12's contract v1 (`POST /v1/chat/completions`, bearer key).
  Switching to the Stage 17 gateway is then configuration (S18_GATEWAY=http, S18_GATEWAY_URL, S18_GATEWAY_KEY),
  as long as Stage 17 serves contract v1; if it does not, one more class here (pending-integration item).

Both run every message through `redact.redact` first: this is the choke point that keeps card numbers, phone
numbers and emails away from any model. `Recorder` keeps the exact texts sent (already redacted) so the eval can
prove what reached the gateway. Contract v1 has no tool-use field, so the agents ask for tools as JSON text and
code runs them (docs/DECISIONS.md D11).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from aiplatform.clock import SystemClock
from aiplatform.cost import cost_micro_usd
from aiplatform.providers.base import Message, Provider
from aiplatform.registry import ModelRegistry, load_registry
from aiplatform.service import ChatRequest, Platform
from aiplatform.tenants import Tenant, TenantDirectory
from aiplatform.tokens import upper_bound_all
from guestmem import config
from guestmem.redact import redact

REGISTRY_TOML = config.ROOT / "config" / "models.s18.toml"
PROMPT_VERSION = "s18-v1"
MODES = {"scripted": "s18-scripted", "adversarial": "s18-adversarial", "live": "claude-haiku-5-5"}


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    cost_micro_usd: int
    latency_ms: float
    model: str


class ModelGateway(Protocol):
    def complete(self, system: str, messages: list[dict], max_tokens: int, purpose: str) -> Completion: ...


@dataclass
class Recorder:
    """Every text sent to the gateway (after redaction), and the running cost. Read by the eval."""

    sent: list[str] = field(default_factory=list)
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_micro_usd: int = 0

    def add(self, texts: list[str], completion: Completion) -> None:
        self.sent.extend(texts)
        self.calls += 1
        self.input_tokens += completion.input_tokens
        self.output_tokens += completion.output_tokens
        self.cost_micro_usd += completion.cost_micro_usd


def _clean(system: str, messages: list[dict]) -> tuple[str, list[dict]]:
    return redact(system), [{"role": m["role"], "content": redact(str(m["content"]))} for m in messages]


class Stage12InProcess:
    def __init__(self, platform: Platform, tenant: Tenant, alias: str, recorder: Recorder | None = None):
        self.platform, self.tenant, self.alias = platform, tenant, alias
        self.recorder = recorder or Recorder()

    def complete(self, system: str, messages: list[dict], max_tokens: int, purpose: str) -> Completion:
        system, messages = _clean(system, messages)
        started = time.perf_counter()
        result = self.platform.chat(
            self.tenant,
            ChatRequest(
                model=self.alias,
                messages=(Message("system", system), *(Message(m["role"], m["content"]) for m in messages)),
                max_tokens=max_tokens,
                prompt_version=f"{PROMPT_VERSION}:{purpose}",
            ),
        )
        done = Completion(
            result.content,
            result.input_tokens,
            result.output_tokens,
            result.cost_micro_usd,
            (time.perf_counter() - started) * 1000.0,
            result.model,
        )
        self.recorder.add([system, *(m["content"] for m in messages)], done)
        return done


class HttpGateway:
    """Contract v1 over HTTP (stdlib only). Errors surface as RuntimeError with the gateway's error code."""

    def __init__(self, base_url: str, api_key: str, alias: str, recorder: Recorder | None = None, timeout=60.0):
        self.base_url, self._key, self.alias, self.timeout = base_url.rstrip("/"), api_key, alias, timeout
        self.recorder = recorder or Recorder()

    def complete(self, system: str, messages: list[dict], max_tokens: int, purpose: str) -> Completion:
        system, messages = _clean(system, messages)
        body = {
            "model": self.alias,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": max_tokens,
            "prompt_version": f"{PROMPT_VERSION}:{purpose}",
        }
        req = urllib.request.Request(  # noqa: S310 - the URL is the operator's configured gateway
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
            method="POST",
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310
                data = json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            try:
                code = json.loads(exc.read())["error"]["code"]
            except Exception:  # noqa: BLE001 - any unreadable error body
                code = str(exc.code)
            raise RuntimeError(f"gateway error: {code}") from None
        usage = data["usage"]
        done = Completion(
            data["content"],
            int(usage["input_tokens"]),
            int(usage["output_tokens"]),
            int(usage["cost_micro_usd"]),
            (time.perf_counter() - started) * 1000.0,
            data.get("model", ""),
        )
        self.recorder.add([system, *(m["content"] for m in messages)], done)
        return done


def registry_for(mode: str, path: Path = REGISTRY_TOML) -> ModelRegistry:
    if mode not in MODES:
        raise ValueError(f"S18_PROVIDER_MODE must be one of {', '.join(MODES)}")
    registry = load_registry(path)
    registry.promote(config.MODEL_ALIAS, MODES[mode])
    return registry


def build_platform(mode: str, providers: dict[str, Provider], cap_micro_usd: int | None) -> tuple[Platform, Tenant]:
    """The copied Stage 12 core with one tenant, `s18-concierge`, and a budget (no spend without a cap)."""
    budget = cap_micro_usd if cap_micro_usd is not None else 1  # scripted modes cost $0; a budget is still required
    tenant = Tenant(
        id=config.TENANT_ID,
        team="guest-experience",
        key_hashes=(),
        requests_per_minute=10_000,
        tokens_per_day=50_000_000,
        budget_month_micro_usd=budget,
        allowed_models=frozenset({config.MODEL_ALIAS}),
    )
    platform = Platform(
        TenantDirectory([tenant]),
        registry_for(mode),
        providers,
        SystemClock(),
        platform_cap_micro_usd=cap_micro_usd,
        estimate_tokens=upper_bound_all,
        live=mode == "live",
    )
    return platform, tenant


def spend_cap_micro_usd(env=os.environ) -> int:
    raw = (env.get("S18_SPEND_CAP_USD") or "").strip()
    if not raw:
        raise ValueError("live mode needs S18_SPEND_CAP_USD: no spend without a cap")
    cap = round(float(raw) * 1_000_000)
    if not 0 < cap <= 10_000_000:
        raise ValueError("S18_SPEND_CAP_USD must be above 0 and at most the stage cap of $10")
    return cap


def build_gateway(
    mode: str | None = None,
    recorder: Recorder | None = None,
    env=os.environ,
    remaining_micro_usd: int | None = None,
    **provider_kw,
):
    """The gateway the app and the eval use, from configuration. Live mode refuses without a cap and a key.
    `remaining_micro_usd` lowers the budget to what is left of the stage cap (the eval's spend ledger)."""
    mode = mode or env.get("S18_PROVIDER_MODE", "scripted")
    if env.get("S18_GATEWAY", "inprocess") == "http":
        return HttpGateway(env["S18_GATEWAY_URL"], env.get("S18_GATEWAY_KEY", ""), config.MODEL_ALIAS, recorder)
    from guestmem import providers

    if mode == "live":
        cap = spend_cap_micro_usd(env)
        if remaining_micro_usd is not None:
            if remaining_micro_usd <= 0:
                raise ValueError("the stage spend cap is used up")
            cap = min(cap, remaining_micro_usd)
        key = env.get("ANTHROPIC_API_KEY", "")
        if not key.startswith("sk-ant-"):
            raise ValueError("live mode needs ANTHROPIC_API_KEY (a stage-only key) in .env")
        from aiplatform.providers.anthropic_live import AnthropicProvider, make_client

        provs: dict[str, Provider] = {"anthropic": AnthropicProvider(make_client(key))}
    else:
        cap = None
        provs = {
            "s18-scripted": providers.ScriptedConcierge(),
            "s18-adversarial": providers.Adversarial(**provider_kw),
        }
    platform, tenant = build_platform(mode, provs, cap)
    return Stage12InProcess(platform, tenant, config.MODEL_ALIAS, recorder)


def cost_of(model_id: str, input_tokens: int, output_tokens: int) -> int:
    """Micro-dollars for a model in this registry (used by reports)."""
    return cost_micro_usd(load_registry(REGISTRY_TOML).model(model_id), input_tokens, 0, output_tokens)
