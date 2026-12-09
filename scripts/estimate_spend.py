"""Estimate the cost of every Part 5 live run, at $0, from token counts measured on the scripted runs.

    python scripts/estimate_spend.py              # table in priority order, with the formula
    python scripts/estimate_spend.py --cap 2.00   # mark which runs fit in the approved budget

Formula, for one live run of the dev set (41 cases, with the memory-off re-runs of the memory cases):

    cost = calls x F x (w_in x T x p_in + o x p_out)

    calls  model calls measured on the cooperative scripted run (arm C)
    F      how many more calls the live model makes than the script (more tool steps, retries of a bad plan)
    w_in   input words per call, measured on arm C (the copied gateway counts words for scripted models)
    T      real tokens per word (prompts are English plus JSON; a word is more than one token)
    o      output tokens per call (the script writes short JSON; the live model writes full replies;
           the ceiling is MAX_TOKENS = 700)
    p_in, p_out   Claude Haiku 5.5 prices from config/models.s18.toml (micro-dollars per million tokens)

A held-out run is the dev cost times the ratio of input words measured on the held-out and dev sets with arm A
(both sets were run with the same script). Estimates, not results: the live ledger replaces them after run 1.
"""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "eval" / "reports"
MODELS = ROOT / "config" / "models.s18.toml"
LIVE_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 700  # src/guestmem/agents.py

# F, T, o. "low" keeps the scripted run's own output length.
SCENARIOS = {
    "low": {"F": 1.0, "T": 1.3, "o": None},
    "base": {"F": 1.5, "T": 1.5, "o": 150},
    "high": {"F": 2.0, "T": 2.0, "o": MAX_TOKENS},
}


def _summary(pattern: str, reports: Path) -> dict:
    found = sorted(reports.glob(f"{pattern}/summary.json"))
    if not found:
        raise SystemExit(f"no saved report matches {pattern} in {reports}")
    return json.loads(found[-1].read_text(encoding="utf-8"))["runs"][0]


def measured(reports: Path = REPORTS) -> dict:
    c = _summary("dev-armC-*", reports)
    dev_a = _summary("dev-armA-*", reports)
    held_a = _summary("heldout-armA-*", reports)
    return {
        "calls": c["model_calls"],
        "input_words": c["input_tokens"],
        "output_words": c["output_tokens"],
        "guest_requests": c["guest_requests"],
        "heldout_scale": held_a["input_tokens"] / dev_a["input_tokens"],
    }


def prices(models: Path = MODELS) -> dict:
    m = tomllib.loads(models.read_text(encoding="utf-8"))["models"][LIVE_MODEL]
    return {"p_in": m["input_price"] / 1e12, "p_out": m["output_price"] / 1e12}  # dollars per token


def dev_run_cost(meas: dict, price: dict, scenario: dict) -> float:
    w_in = meas["input_words"] / meas["calls"]
    o = scenario["o"] if scenario["o"] is not None else meas["output_words"] / meas["calls"] * scenario["T"]
    return meas["calls"] * scenario["F"] * (w_in * scenario["T"] * price["p_in"] + o * price["p_out"])


def plan(meas: dict) -> list[tuple[str, float]]:
    """Part 5 runs in priority order, each as a number of dev-run equivalents."""
    per_request = 1 / meas["guest_requests"]
    return [
        ("1. Dev set, live run 1: first multi-part (M4) and memory-lift (M5) numbers; checks the live path", 1.0),
        ("2. Dev set, live runs 2-3: M4 and M5 over the pre-registered 3 runs", 2.0),
        ("3. Held-out set, live, 3 runs, once: the pre-registered M4 and M5", 3 * meas["heldout_scale"]),
        ("4. Live video: 2 guests, about 8 requests, up to 2 takes", 16 * per_request),
        ("5. Latency re-run: 1 dev run, after 'machine is free' (provisional numbers)", 1.0),
    ]


def table(meas: dict, price: dict, cap: float) -> str:
    unit = {name: dev_run_cost(meas, price, s) for name, s in SCENARIOS.items()}
    lines = [
        f"Measured on the scripted run (arm C): {meas['calls']} calls, {meas['input_words']:,} input words, "
        f"{meas['output_words']:,} output words, {meas['guest_requests']} guest requests. "
        f"Held-out / dev input ratio (arm A): {meas['heldout_scale']:.3f}.",
        f"Prices ({LIVE_MODEL}): ${price['p_in'] * 1e6:.2f} input, "
        f"${price['p_out'] * 1e6:.2f} output per million tokens.",
        "",
        "| Run (priority order) | Low | Base | High | Base, cumulative | Fits the cap at high? |",
        "|---|---|---|---|---|---|",
    ]
    cum_base = cum_high = 0.0
    for name, units in plan(meas):
        cum_base += units * unit["base"]
        cum_high += units * unit["high"]
        lines.append(
            f"| {name} | ${units * unit['low']:.4f} | ${units * unit['base']:.4f} | ${units * unit['high']:.4f} "
            f"| ${cum_base:.4f} | {'yes' if cum_high <= cap else 'NO'} (${cum_high:.3f} of ${cap:.2f}) |"
        )
    total = {k: sum(u for _, u in plan(meas)) * v for k, v in unit.items()}
    scen = [f"{k}: F={s['F']}, T={s['T']}, o={s['o'] or 'measured x T'}" for k, s in SCENARIOS.items()]
    lines += [
        f"| **All five** | **${total['low']:.3f}** | **${total['base']:.3f}** | **${total['high']:.3f}** | | |",
        "",
        "Scenarios: " + "; ".join(scen),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cap", type=float, default=2.00, help="approved budget in dollars")
    args = p.parse_args(argv)
    print("Estimates at $0 from saved scripted reports. Simulated client, synthetic data.\n")
    print(table(measured(), prices(), args.cap))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
