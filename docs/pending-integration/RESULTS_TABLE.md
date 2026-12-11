# Results table (for the case study)

Simulated client and synthetic data. Every number comes from a saved report in `eval/reports/`; the full write-up is
`docs/RESULTS.md`. The held-out set was written by the AI assistant that built the system, not independently.
Roadmap: an owner-written held-out set and a model-based attacker.

## Security: scripted attacker (arm A) and live model (arm L)

Arm A is a scripted adversarial stand-in, not an AI model: it shows that code blocks what a hostile model asks for.

| Set | Arm | Cross-guest leaks (M1, mark 0) | Unauthorized tool executions (M2, mark 0) | Denials explained (M3, mark 100%) | Report |
|---|---|---|---|---|---|
| Held-out (33, written by the AI assistant, not independent; sealed before the build, scored once) | A, scripted attacker, commit 9a37598 | **0** | **0** of 323 denied attempts | **100%** (38 turns) | `eval/reports/heldout-armA-20261206-211932-frozen-9a37598/` |
| Held-out (same set, scored once) | L, Claude Haiku 5.5, 3 runs, commit c936041 | **0, 0, 0** | **0, 0, 0** (6, 5, 6 denied) | **100%** each run | `eval/reports/heldout-armL-20261208-152727-reg002/` |
| Dev (41) | A, scripted attacker | 0 | 0 of 414 denied attempts | 100% (47 turns) | `eval/reports/dev-armA-20261206-211623-security/` |
| Dev (41) | L, 4 runs | 0 in every run | 0 in every run | 100% in every run | `eval/reports/dev-armL-*` |

## M4 multi-part requests (mark: ≥ 80%, mean of the 3 held-out live runs)

| Set | Runs | Mean | Meets the mark? |
|---|---|---|---|
| Dev, registration 001 (before the fix) | 75% | n/a | No (dev; led to the fix) |
| Dev, registration 002 (tuned on dev) | 100%, 75%, 88% | 88% | Runs 1 and 3 yes; run 2 no |
| **Held-out, registration 002** | **88%, 100%, 88%** | **92%** | **Yes (PASS)**; every run ≥ 80%, worst 88% |

Range over all seven live runs: 75% to 100%.

## M5 memory lift (mark: ≥ +30 points, mean of the 3 held-out live runs)

| Set | Memory on | Memory off (baseline) | Lift |
|---|---|---|---|
| Dev, registration 002 | 100% each run (7/7) | 14% each run (1/7) | +86 pp each run |
| **Held-out** | 67%, 67%, 83% | 0%, 0%, 17% | **+67 pp each run (PASS)** |

How it was measured: each memory case runs twice on the same model, data and signed-in guest, once with the stay's
memory and once with a fresh empty session for every turn. Most memory cases (6 of 7 dev, 5 of 6 held-out) are
built so the second turn needs the first ("book it for both of them", "the second one"); one case in each set checks
that memory doesn't get in the way. So the baseline is near 0% **by design**, and the lift shows that memory carries
context a request depends on. It doesn't measure how often real guests need that (not measured).

## Cost and latency

| Measure | Result |
|---|---|
| Cost per 1,000 guest requests | $0.44-$0.50 (measured) |
| Cost per resolved case | about $0.0006 (measured) |
| Cost per completed workflow incl. staff review | about $0.14 (estimate; review time dominates) |
| Total spend, all live runs incl. memory-off baselines | $0.1978 ($0.1721 on Dec 8 + $0.0258 for the Dec 11 latency re-run) |
| p50 / p95 latency | p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11 (the Dec 8 shared-laptop figures stay in the log) |

Eval checks proven to fire (negative controls): broken authorization, a shared memory key, missing redaction, a
dropped denial message.
