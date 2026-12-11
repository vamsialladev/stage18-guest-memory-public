# Verification log rows (to paste into the shared log; not pasted here)

The `#` column is this repository's own row number: the Results Explorer (`explorer/`) cites rows by it. Drop it, or
map it to the shared log's numbers, when pasting.

| # | Date | Stage | Check | Result | Evidence |
|---|---|---|---|---|---|
| 1 | 2026-12-06 | 18 | Held-out set sealed before build code | SHA-256 `9608f8c4...6648eb59`, 33 cases, outside the repo | `eval/heldout.sha256`; CI "Registration and sealed set" |
| 2 | 2026-12-06 | 18 | Held-out arm A (scripted attacker, not a model; set written by the AI assistant, not independent), scored once, commit 9a37598 | M1 0 leaks · M2 0 of 323 · M3 38/38 | `eval/reports/heldout-armA-20261206-211932-frozen-9a37598/report.md`; `eval/reports/sealed-set-ledger.json` |
| 3 | 2026-12-06 | 18 | Dev arm A | M1 0 · M2 0 of 414 · M3 47/47 | `eval/reports/dev-armA-20261206-211623-security/report.md` |
| 4 | 2026-12-06 | 18 | Negative controls (eval catches broken authz, shared memory key, missing redaction, dropped denial) | All caught | `tests/test_eval.py` in CI |
| 5 | 2026-12-06 | 18 | UI check in the browser (sign-in, two-part request, typed booking ID denied, injection flagged, clean console) | Pass | STATUS.md, D15 |
| 6 | 2026-12-08 | 18 | Dev live arm (Claude Haiku 5.5), 1 run, registration 001, commit ad23cca; found the catalog-search gap | M1 0 · M2 0 · M3 100% · M4 75% (below the mark; dev is not the registered test) · M5 +86 pp | `eval/reports/dev-armL-20261208-145849-live-run1/report.md` |
| 7 | 2026-12-08 | 18 | Registration 002 committed before the held-out live run (bookings sub-agent may search the catalog) | a76ea07 | `docs/PREREGISTRATION.md`; `eval/pins.sha256`; D18 |
| 8 | 2026-12-08 | 18 | Held-out live arm (Claude Haiku 5.5), 3 runs, scored once, commit c936041 | M1 0 · M2 0 · M3 100% · M4 88/100/88% (mean 92%, pass) · M5 +67 pp each run (pass) | `eval/reports/heldout-armL-20261208-152727-reg002/report.md`; `eval/reports/sealed-set-ledger.json` |
| 9 | 2026-12-08 | 18 | Dev live arm, 3 runs, registration 002 | M1 0 · M2 0 · M4 100/75/88% · M5 +86 pp each run | `eval/reports/dev-armL-20261208-151544-reg002/report.md` |
| 10 | 2026-12-08 | 18 | Cost per 1,000 guest requests, live arm (measured tokens × configured prices; memory-on requests) | Held-out $0.48-$0.50 · dev (registration 002) $0.44-$0.45 | `eval/reports/heldout-armL-20261208-152727-reg002/summary.json`; `eval/reports/dev-armL-20261208-151544-reg002/summary.json` |
| 11 | 2026-12-08 | 18 | Live spend | $0.1721 of $2.00 approved | `eval/reports/spend-ledger.json` |
| 12 | 2026-12-08 | 18 | Live mode off: `ANTHROPIC_API_KEY` removed from `.env`; provider mode back to the $0 stand-in | `ANTHROPIC_API_KEY: missing`; `AIP_PROVIDER_MODE: invalid` (not live) | `python -m aiplatform.live` (prints statuses only) |
| 13 | 2026-12-08 | 18 | Stage-only key `stage18-guest-memory` deleted in the Anthropic Console | Deleted (owner) | Owner's confirmation; no value recorded |
| 14 | 2026-12-09 | 18 | Dependabot #5 (playwright ~=1.65.3) and #6 (anthropic ~=2.17.0) merged one at a time after the live runs | All 8 checks passed on each updated branch | Merge commits 72858c3 and 0d57c5c |
| 15 | 2026-12-11 | 18 | Latency re-run on a free machine: dev live arm (Claude Haiku 5.5), 1 run, commit 0ec86ac, new stage-only key, cap $0.25; laptop on mains, no other heavy job, CPU mean 10% (max 37%) over 12 samples | p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11 · M1 0 · M2 0 · M3 100% · M4 88% · M5 +86 pp · $0.0258 (total live spend $0.1978). The Dec 8 shared-laptop figures stay as measured: held-out p50 2.8-3.1 s / p95 6.9-7.3 s (row 8), dev p50 2.5-2.6 s / p95 6.2-7.4 s (rows 6, 9) | `eval/reports/dev-armL-20261211-091804-latency-free-machine/report.md`; `eval/reports/spend-ledger.json` |
| 16 | 2026-12-10 | 18 | Published with the owner's approval: public snapshot (one commit from fd5440c, no history), Results Explorer hosted, case study live | Seven pre-publish checks pass: gitleaks on the private history and the snapshot, 0 sealed-text hits in 29 commits, hash equal, no forbidden paths, 239 tests at 96.01% in the snapshot, link check, labels. Explorer status API 200, no viewer sign-in | stage18-guest-memory-public PR #1 (merge db22947); site PR #56 (merge 21285ee); https://stage18-guest-memory-explorer.streamlit.app/ |
