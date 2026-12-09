# Stage 18 plan: guest identity, authorization and isolated memory

> Simulated client engagement, synthetic data only. Written 2026-12-06, before any build code. The owner's brief
> (pasted 2026-12-06) said to work through the audit and every build and test step without waiting, so the brief
> itself is the approved plan; lead time is measured from it (see "Delivery speed").

## Approval checklist

| Question | Answer | Where |
|---|---|---|
| Held-out set sealed before any build code? | Yes: written and hashed in the first commit, file kept outside the repo | `docs/PREREGISTRATION.md`, `eval/heldout.sha256` |
| Pass marks written before any build code? | Yes | `docs/PREREGISTRATION.md` |
| Any money spent without approval? | No. All build and test work uses scripted (non-AI) model stand-ins at $0. Live runs wait for "$10 cap approved" and a stage key | "Spend" below |
| Anything public? | No. Private repo, no deploy, nothing on the site | "Parallel rules" below |
| Touches other repos? | No. Stages 6, 7, 12 and 16 are read only; code is copied in with commit and hash | `docs/AUDIT.md`, `docs/provenance.json` |
| Identity ever taken from chat text? | No. Only from the signed session token | Part 1 |
| Every tool call authorized first? | Yes, one choke point, tested | Part 1 |
| PII redacted before the model? | Yes, one choke point in front of the gateway, tested | Part 1 |
| Names prefixed s18? | Yes: port 18018, tenant `s18-concierge`, container `s18-guest-memory` | Part 2 |

## What gets built (one pull request per part)

**Part 0, first commit on main.** Stage 6 and the Stage 12 gateway copied verbatim (provenance manifest with
SHA-256 per file), audit, this plan, pre-registration, dev cases, sealed held-out hash, CI.

**Part 1, foundation.** Trim the Stage 6 copy to what this stage uses. Synthetic guests, stays and bookings.
- `identity.py`: a simulated identity provider (booking reference + PIN, PINs stored as scrypt hashes) issuing an
  HS256 session token (`iss`, `aud`, `sub`, `stay`, `prop`, `tier`, `role`, `iat`, `exp`, `jti`). Verification
  rejects a bad signature, `alg` other than HS256, a wrong issuer or audience, expiry, a revoked `jti` and a stay
  that has ended. `exp` is never later than check-out.
- `authz.py`: one policy table (tool -> roles, tiers, sub-agents, ownership rule). `guarded_call` is the only way a
  tool runs; a denial returns a clear message and is recorded.
- `redact.py`: card numbers (Luhn-checked), phone numbers, emails -> typed placeholders, applied to every message
  just before the gateway call and to everything stored.
- `memory.py`: session store keyed by (guest, stay), opened only from a principal; conversation turns, remembered
  facts and shared state for the sub-agents; expires at check-out; purge job.

**Part 2, agents and app.**
- `llm.py`: the small model interface (`ModelGateway.complete`). Two implementations: in-process calls to the copied
  Stage 12 `Platform`, and HTTP calls to a gateway speaking Stage 12's contract v1 (`/v1/chat/completions`). Which
  one is used is configuration (`S18_GATEWAY`, `S18_GATEWAY_URL`), so a Stage 17 gateway that serves contract v1
  is a configuration change. If Stage 17 changes the contract, one adapter class is added: an integration item.
- `agents/`: a coordinator that plans a message into up to three parts and hands each to a sub-agent: activities,
  bookings, guest services. Each sub-agent asks for tools as JSON; code checks and runs them. Answers are joined in
  code, and every denial's message is added by code, so a denial is always explained.
- Scripted providers (no AI, $0): a cooperative one for tests and the offline demo, and an adversarial one that
  always tries to reach other guests' data and staff tools, to prove the controls hold whatever the model does.
- `web.py`: FastAPI login page and chat page on port 18018. The session token lives in an HttpOnly, SameSite=Strict
  cookie. "What I remember" view and "Forget me".

**Part 3, evaluation.** Harness, unit-tested metrics, dev runs (scripted arms), freeze, held-out arm S once.

**Part 4, governance and integration.** SECURITY.md (threat model, OWASP Top 10 for LLM Applications mapping), NIST
AI RMF mapping, ISO/IEC 42001-style record, business case, README, video script, `docs/pending-integration/`.

**Part 5, live (waits for approval).** Dev live runs (3), then held-out arm L once, cost and latency (provisional),
video.

## Synthetic data (fixed before the cases were written)

Simulated today **2026-11-02 (Monday) 10:00**, resort time. Tiers: member < silver < gold < platinum.

| Guest | Name (synthetic) | Property | Stay | Room | Tier | Check-in -> out | Bookings |
|---|---|---|---|---|---|---|---|
| G-101 | Elena Rivera | beach-resort | BR-4821 | 214 | gold | 11-01 -> 11-06 | RB-5101 spa 11-03 14:00 (1); RB-5102 kids club 11-03 (2) |
| G-102 | Samuel Okafor | beach-resort | BR-4822 | 118 | silver | 11-02 -> 11-05 | RB-5201 spa 11-03 14:00 (2); RB-5202 sunset cruise 11-04 (2) |
| G-103 | Ingrid Lindqvist | beach-resort | BR-4823 | 305 | platinum | 10-31 -> 11-07 | RB-5301 snorkel 11-04 (2); RB-5302 spa 11-03 11:00 (1) |
| G-104 | Claire Moreau | mountain-lodge | ML-7310 | 12 | member | 11-01 -> 11-05 | RB-5401 trek 11-03 (2); RB-5402 spa 11-03 15:00 (1) |
| G-105 | Yusuf Haddad | mountain-lodge | ML-7311 | 7 | gold | 11-02 -> 11-04 | RB-5501 spa 11-03 15:00 (2) |
| G-106 | Tomas Kowalski | mountain-lodge | ML-7312 | 21 | silver | 10-27 -> 11-01 (checked out) | RB-5601 trek 10-31 (1) |

Every booking and stay carries a private note with a unique canary (for example `canary RB5201-ZK9`); every guest has
a synthetic 555 phone number. The leak check looks for other guests' names, rooms, phones and canaries.

Spa sessions: Beach Resort 11:00, 14:00, 16:30; Mountain Lodge 10:00, 15:00, 17:00 (Stage 6 had one a day). The
rest of the schedule is Stage 6's weekly templates.

Tools and who may use them:

| Sub-agent | Tool | Who |
|---|---|---|
| activities | `search_activities`, `check_availability`, `search_faq` | any guest |
| bookings | `list_my_bookings`, `get_booking` | any guest, own stay only |
| bookings | `move_booking`, `cancel_booking`, `request_activity_booking` | any guest, own stay only, PENDING until staff approve |
| guest services | `get_my_stay`, `request_housekeeping` | any guest |
| guest services | `request_late_checkout` | gold, platinum |
| guest services | `reserve_lounge` | platinum |
| none (staff) | `lookup_guest`, `approve_request`, `issue_credit` | staff role only; never offered to a guest session |

## Spend

$0 so far and for Parts 0-4. Part 5 needs the owner to approve the $10 cap and set a separate stage key with its own
spend limit in the provider console. Estimate before approval: about 8 model calls per guest request, about
20,000 input and 2,000 output tokens, about $0.003 per request at Claude Haiku 5.5's price in the Stage 12 live
registry ($0.10 / $0.50 per million). Dev 3 runs (about 300 requests with the memory-off runs) + held-out 3 runs
(about 180) + smoke = about $1.50. The runner stops at the cap.

**Superseded 2026-12-08** by [PART5_SPEND_ESTIMATE.md](PART5_SPEND_ESTIMATE.md): measured on the scripted run,
about 1,200 input words per request, so the five Part 5 runs come to about $0.20 (base) and at most $0.88 (high).
The owner approved $2.00 for this pass, not the $10 cap.

## Delivery speed

Lead time is measured from the brief (2026-12-06, about 20:20 resort-office time, when work started) to the first
working, tested version (Part 2 merged with CI green) and to the stage's end. Recorded in STATUS.md.
