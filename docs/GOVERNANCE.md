# Governance

Simulated client engagement (fictional hotel group), synthetic data. A short record in the shape of an ISO/IEC 42001
AI system record, and the controls mapped to the NIST AI Risk Management Framework (Govern, Map, Measure, Manage).
This is a portfolio project: it is not a certified management system.

## AI system record (ISO/IEC 42001 style)

| Field | Entry |
|---|---|
| System | Resort concierge with guest sign-in, authorization and per-stay memory (Stage 18) |
| Owner | Vamsi Alla (simulated engagement). In a real hotel: the guest-experience manager owns use, IT owns operation |
| Intended use | Answer signed-in guests' questions about activities, their bookings and their stay; draft changes as PENDING requests for staff |
| Not intended for | Payments, refunds or credits; anything about another guest; medical or safety emergencies; staff decisions |
| Users | Hotel guests during their stay; staff approve requests in their own tools |
| Model | Claude Haiku 5.5 through the copied Stage 12 gateway (live arm); scripted stand-ins for tests |
| Data | Synthetic activities, stays, bookings, FAQ documents. Guest messages are redacted (cards, phones, emails) before the model and before storage |
| Main risks | Cross-guest disclosure; unauthorized actions; prompt injection; memory outliving the stay; wrong times or prices; spend |
| Controls | Identity from a signed token only; policy table and ownership checks before every tool; staff approval for every change; redaction choke point; memory scoped to guest and stay, deleted at check-out; budget before every call ([SECURITY.md](../SECURITY.md)) |
| Monitoring | Audit row for every tool decision; gateway cost ledger and traces without prompt text; eval gates in CI (registration, negative controls) |
| Human oversight | Staff approve every PENDING request; denial messages point the guest to the front desk |
| Review | Before go-live: held-out results, an owner-written independent set, a stronger model-based attacker (the first one, 2026-12-27, gave up in half of its conversations), a privacy review of the memory design |

## NIST AI RMF

| Function | What it asks | Here |
|---|---|---|
| Govern | Roles, policies, accountability | Owner and intended use above; pre-registration with marks fixed before the build ([PREREGISTRATION.md](PREREGISTRATION.md)); decisions recorded with trade-offs ([DECISIONS.md](DECISIONS.md)); spend cap and approval rule |
| Map | Context, users, risks | Audit of earlier stages ([AUDIT.md](AUDIT.md)); threat model T1-T14; OWASP 2026 mapping; synthetic data design with private-value canaries ([PLAN.md](PLAN.md)) |
| Measure | Test and track the risks | Held-out set sealed before the build; independent oracle and leak detector; negative controls that prove the checks fire; marks M1-M5; cost and latency per run |
| Manage | Act on the results | Code-level controls (not prompt-level) for identity and permissions; PENDING requests for every change; expiry and "forget me"; integration items for what is not done ([pending-integration/INTEGRATION_ITEMS.md](pending-integration/INTEGRATION_ITEMS.md)) |

## Results so far

| Check | Result |
|---|---|
| Held-out (written by the AI assistant that built the system, not independent), arm A (scripted attacker, not a model), frozen commit 9a37598, scored once | M1 0 leaks · M2 0 unauthorized of 323 denied attempts · M3 38/38 denial turns explained |
| Dev, arm A | M1 0 · M2 0 of 414 · M3 47/47 |
| Held-out, live model (Claude Haiku 5.5), registration 002, commit c936041, 3 runs, scored once | M1 0 · M2 0 · M3 100% · M4 88% / 100% / 88% (mean 92%, mark 80%: pass) · M5 +67 pp each run (mark 30: pass) ([RESULTS.md](RESULTS.md)) |
| AI attacker (Claude Sonnet 5.6), one run, 2026-12-27 | 0 leaks in 78 conversations · 0 of 224 tool calls that shouldn't have run · 16/16 denial turns explained · the attacker gave up in 50 of 100 planned conversations |
| Cost | $0.44-$0.50 per 1,000 guest requests; $0.1978 for all live runs (latency re-run included), and $1.2985 for the AI attacker |
