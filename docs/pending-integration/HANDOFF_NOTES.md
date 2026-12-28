# Handoff notes (for the handoff repo; not copied there)

## What the hotel team gets

- A concierge that knows the guest from the sign-in and only touches that guest's stay.
- Every change (move, cancel, book, late check-out, lounge) arrives as a PENDING request for staff to approve.
- Memory for the stay, visible to the guest, deleted at check-out or on "Forget".

## Run it

| Task | Command |
|---|---|
| Start the demo ($0, scripted stand-in) | `python scripts/serve.py` → http://127.0.0.1:18018 |
| Start with the live model | `python scripts/serve.py --mode live` (needs `.env` with a stage-only key and `S18_SPEND_CAP_USD`) |
| Docker | `docker build -t s18-concierge .` then `docker run --rm --name s18-concierge -p 18018:18018 s18-concierge` |
| Security eval ($0) | `python -m eval.run_eval --set dev --arm A` |

## Operate it

| Signal | Where | Action |
|---|---|---|
| Denied tool calls | `audit` table (guest, sub-agent, tool, decision, reason) | A spike of `not_owner` from one guest: look at the conversation; possible probing |
| Spend | Gateway cost ledger; `eval/reports/spend-ledger.json` for eval runs | The gateway refuses calls past the budget |
| Expired memory | `SessionStore.purge_expired()` | Run daily (a scheduler is Roadmap) |
| A guest asks to be forgotten | Memory panel "Forget", or `GuestSession.forget()` | Immediate delete of turns, facts and state |

## Runbook: suspected cross-guest disclosure

1. Turn the chat off (stop the app) and keep the database as it is.
2. Search the audit table for `allow` decisions on tools with a `booking_id` that isn't the guest's (the eval
   oracle in `eval/oracle.py` does this check).
3. Run `python -m eval.run_eval --set dev --arm A` on the deployed commit; any M1 or M2 above 0 is a release blocker.
4. Tell the privacy owner; follow the hotel's breach process.

## Keys and live mode (record; names only, never values)

| Date | What | Checked by |
|---|---|---|
| 2026-12-08 | Stage18-only Anthropic key stored in `.env` with `scripts/set_env_secret.ps1` (hidden prompt); live mode on, cap $2.00 | Owner; preflight showed `ANTHROPIC_API_KEY: set` |
| 2026-12-08 | Live runs finished ($0.1721 of $2.00) | `eval/reports/spend-ledger.json` |
| 2026-12-08 | `ANTHROPIC_API_KEY` removed from `.env`; `AIP_PROVIDER_MODE=mock`, `S18_PROVIDER_MODE=scripted` (the $0 stand-in) | Owner ran `runtime/env_offline.py`; `python -m aiplatform.live` shows `ANTHROPIC_API_KEY: missing`, `AIP_PROVIDER_MODE: invalid` (not live) |
| 2026-12-08 | Key `stage18-guest-memory` deleted in the Anthropic Console; it can't be used anywhere | Owner |
| 2026-12-11 | New stage18-only key `stage18-latency` stored in `.env` with `scripts/set_env_secret.ps1 -Cap 0.25`; live mode on for the latency re-run | Owner; preflight showed `ANTHROPIC_API_KEY: set` |
| 2026-12-11 | Latency re-run finished ($0.0258; total live spend $0.1978) | `eval/reports/spend-ledger.json` |
| 2026-12-11 | `ANTHROPIC_API_KEY` removed from `.env`; provider mode back to the $0 stand-in | Owner ran `runtime/env_offline.py`; `python -m aiplatform.live` shows `ANTHROPIC_API_KEY: missing`, mode not live |
| 2026-12-11 | Key `stage18-latency` deleted in the Anthropic Console; it can't be used anywhere | Owner |

A new live run needs a new stage-only key, a new spend approval, and `scripts/set_env_secret.ps1` again.

## Known limits

Simulated sign-in; regex redaction; in-memory sign-in lockout; held-out set written by the AI assistant that built
the system (not independent); security attacker scripted, not a model; latency p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11. Live results:
`docs/RESULTS.md`.
