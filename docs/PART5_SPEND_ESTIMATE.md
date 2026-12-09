# Part 5 spend estimate (made at $0, before any live call)

> Simulated client, synthetic data. Estimates, not results. Produced by `python scripts/estimate_spend.py --cap 2.00`
> from saved scripted reports and the model prices in `config/models.s18.toml`. Approved for this pass: **$2.00**
> (owner, 2026-12-08). The live spend ledger (`eval/reports/spend-ledger.json`) replaces these numbers after run 1.

## Formula

For one live run of the dev set (41 cases, plus the memory-off re-runs of the memory cases):

    cost = calls × F × (w_in × T × p_in + o × p_out)

| Symbol | Meaning | Value |
|---|---|---|
| calls | Model calls on the cooperative scripted run (arm C, `eval/reports/dev-armC-20261206-211500-harness-check`) | 154 (measured) |
| w_in | Input words per call on that run (the copied gateway counts words for scripted models) | 55,632 / 154 = 361 (measured) |
| F | How many more calls the live model makes than the script | low 1.0 · base 1.5 · high 2.0 |
| T | Real tokens per word (English prompt plus JSON) | low 1.3 · base 1.5 · high 2.0 |
| o | Output tokens per call | low: scripted 14.6 words × T · base 150 · high 700 (`MAX_TOKENS`, the ceiling) |
| p_in, p_out | Claude Haiku 5.5, from `config/models.s18.toml` | $0.10 and $0.50 per million tokens |

A held-out run is the dev-run cost × 0.808, the ratio of input words on the held-out and dev sets measured with the
same scripted attacker (177,697 / 220,043).

Worked base case: 154 × 1.5 × (361 × 1.5 × $0.10/M + 150 × $0.50/M) = 231 × ($0.0000542 + $0.000075) = **$0.0298**.

## Runs, in priority order

Memory lift (M5) and multi-part success (M4) come first.

| Run (priority order) | Low | Base | High | Base, cumulative | Fits $2.00 at high? |
|---|---|---|---|---|---|
| 1. Dev set, live run 1: first M4 and M5 numbers; checks the live path | $0.0087 | $0.0298 | $0.1301 | $0.0298 | yes ($0.130) |
| 2. Dev set, live runs 2-3: M4 and M5 over the pre-registered 3 runs | $0.0174 | $0.0597 | $0.2601 | $0.0895 | yes ($0.390) |
| 3. Held-out set, live, 3 runs, once: the pre-registered M4 and M5 | $0.0211 | $0.0723 | $0.3151 | $0.1618 | yes ($0.705) |
| 4. Live video: 2 guests, about 8 requests, up to 2 takes | $0.0030 | $0.0102 | $0.0443 | $0.1720 | yes ($0.750) |
| 5. Latency re-run: 1 dev run, after "machine is free" | $0.0087 | $0.0298 | $0.1301 | $0.2018 | yes ($0.880) |
| **All five** | **$0.059** | **$0.202** | **$0.880** | | |

Everything fits in $2.00 even at the high end. Base case about $0.20; high case $0.88.

## Rules for the pass

- After run 1, re-estimate from the live ledger (real tokens from the provider). If the rest no longer fits what is
  left of $2.00, run what fits in this order, then stop and report what is left and its cost.
- The runner enforces the cap: each run's budget is $2.00 minus what the ledger already shows, and the copied
  gateway refuses a call whose worst case (one token per byte of input, 700 output tokens) would pass it.
- Run 3 happens only if runs 1-2 need no change to `src/`. If they do, registration 002 comes first (D17), and the
  held-out result is reported under it.
- Run 5 waits for the owner's "machine is free" (after Stage 15's GPU sessions and Stage 17's load test). Latency
  from runs 1-4 is reported as provisional only.
- The earlier guess in `docs/PLAN.md` (about 20,000 input tokens per request, about $1.50 in all) is superseded:
  the scripted run measured about 1,200 input words per request.
