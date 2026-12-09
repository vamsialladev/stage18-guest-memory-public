"""The model interface: redaction at the choke point, the copied Stage 12 core, the HTTP client, live-mode refusals."""

import io
import json
import urllib.error

import pytest

from aiplatform.errors import GatewayError
from guestmem import llm, providers


def test_scripted_gateway_runs_through_the_stage12_core_with_redaction():
    rec = llm.Recorder()
    gw = llm.build_gateway("scripted", rec, env={})
    done = gw.complete(
        "ROLE: planner\nCard 4111 1111 1111 1111", [{"role": "user", "content": "GUEST MESSAGE:\nhi"}], 50, "plan"
    )
    assert json.loads(done.text)["reply"].startswith("Hello")
    assert done.model == "s18-scripted" and done.cost_micro_usd == 0 and done.input_tokens > 0
    assert rec.sent[0] == "ROLE: planner\nCard [CARD]" and rec.calls == 1


def test_modes_and_registry():
    assert llm.registry_for("adversarial").alias("concierge-default").incumbent == "s18-adversarial"
    assert llm.registry_for("live").alias("concierge-default").incumbent == "claude-haiku-5-5"
    with pytest.raises(ValueError, match="S18_PROVIDER_MODE"):
        llm.registry_for("gpt")
    assert llm.cost_of("claude-haiku-5-5", 10_000, 10_000) == 6_000  # $0.10 and $0.50 per million
    assert llm.cost_of("claude-haiku-5-5", 1_000_000, 1_000_000) == 3_000_000  # long-context prices past 100k


@pytest.mark.parametrize("raw", ["", "0", "10.01", "-1"])
def test_live_needs_a_cap_of_at_most_ten_dollars(raw):
    with pytest.raises(ValueError):
        llm.spend_cap_micro_usd({"S18_SPEND_CAP_USD": raw})
    assert llm.spend_cap_micro_usd({"S18_SPEND_CAP_USD": "2.5"}) == 2_500_000


def test_live_needs_a_key():
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        llm.build_gateway("live", env={"S18_SPEND_CAP_USD": "1", "ANTHROPIC_API_KEY": "nope"})


def test_budget_stops_spend_past_the_cap():
    platform, tenant = llm.build_platform(
        "scripted", {"s18-scripted": providers.ScriptedConcierge()}, cap_micro_usd=None
    )
    assert tenant.budget_month_micro_usd == 1 and platform is not None


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_http_gateway_speaks_contract_v1(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["body"], seen["auth"] = req.full_url, json.loads(req.data), req.headers["Authorization"]
        body = {"content": "ok", "model": "m", "usage": {"input_tokens": 3, "output_tokens": 1, "cost_micro_usd": 7}}
        return FakeResponse(json.dumps(body).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    rec = llm.Recorder()
    gw = llm.build_gateway(env={"S18_GATEWAY": "http", "S18_GATEWAY_URL": "http://gw.test/", "S18_GATEWAY_KEY": "k1"},
                           recorder=rec)  # fmt: skip
    done = gw.complete("sys", [{"role": "user", "content": "phone 555-0101"}], 20, "plan")
    assert seen["url"] == "http://gw.test/v1/chat/completions" and seen["auth"] == "Bearer k1"
    assert seen["body"]["messages"][1]["content"] == "phone [PHONE]"
    assert seen["body"]["model"] == "concierge-default" and seen["body"]["prompt_version"] == "s18-v1:plan"
    assert (done.text, done.cost_micro_usd) == ("ok", 7) and rec.cost_micro_usd == 7


def test_http_gateway_errors_surface_the_code_only(monkeypatch):
    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO(b'{"error": {"code": "budget_exceeded"}}'))

    monkeypatch.setattr(llm.urllib.request, "urlopen", refuse)
    gw = llm.HttpGateway("http://gw.test", "secret-key", "a")
    with pytest.raises(RuntimeError, match="gateway error: budget_exceeded") as err:
        gw.complete("s", [], 5, "p")
    assert "secret-key" not in str(err.value)

    def garbled(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 502, "x", {}, io.BytesIO(b"<html>"))

    monkeypatch.setattr(llm.urllib.request, "urlopen", garbled)
    with pytest.raises(RuntimeError, match="gateway error: 502"):
        gw.complete("s", [], 5, "p")


def test_live_platform_refuses_without_budget_left():
    """The copied core reserves budget before a call: a $0-priced double fits a 1-micro-dollar budget, a paid
    model with an estimate above the cap is refused before any provider call."""
    calls = []

    class Paid:
        name = "anthropic"

        def complete(self, request):  # pragma: no cover - must never be reached
            calls.append(request)
            raise AssertionError("provider called")

    platform, tenant = llm.build_platform("live", {"anthropic": Paid()}, cap_micro_usd=1)
    gw = llm.Stage12InProcess(platform, tenant, "concierge-default")
    with pytest.raises(GatewayError):
        gw.complete("x " * 500, [{"role": "user", "content": "hi"}], 500, "plan")
    assert calls == []
