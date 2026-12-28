# Stage 18: Guest identity, authorization and isolated memory

[![CI](https://github.com/vamsialladev/stage18-guest-memory-public/actions/workflows/ci.yml/badge.svg)](https://github.com/vamsialladev/stage18-guest-memory-public/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![ruff](https://img.shields.io/badge/lint-ruff-black)
![License MIT](https://img.shields.io/badge/license-MIT-green)

**A resort concierge that knows who it is talking to from the sign-in, never from what they type, checks every tool
call before it runs, and keeps each guest's memory to that guest and that stay.**

> Stage 18 of a **simulated client engagement** for a fictional hotel group (Beach Resort, Mountain Lodge). All
> guests, bookings and stays are **synthetic data**. Published snapshot of a private working repository (one commit, no history); the held-out set appears only as its hash.

<!-- DEMO-VIDEO -->
<!-- AI-NARRATED-DEMO:START -->
<a href="https://vamsialla.com/projects/guest-memory.html#demo"><img src="docs/video/demo-ai-voice.jpg" alt="Demo video, AI-narrated: the Stage 18 Guest Memory Results Explorer showing the held-out results scored once with the live model (0 cross-guest leaks, 0 unauthorized tool calls), a Source popover quoting its log row, the honest labels, multi-part requests at 92% against an 80% mark, the memory lift with its near-zero baseline, the spend and the provisional latency" width="720"></a>

**Demo video (1:46, AI-narrated):** [watch it with sound on vamsialla.com](https://vamsialla.com/projects/guest-memory.html#demo) (GitHub can't play MP4 files from a repo) · [download the MP4](docs/video/demo-ai-voice.mp4) · captions burned in ([text](docs/video/demo-ai-voice.srt)). The narrator is an AI voice (Kokoro); my own-voice version will replace it.
<!-- AI-NARRATED-DEMO:END -->

**Try it live:** [the Results Explorer](https://stage18-guest-memory-explorer.streamlit.app/) (stored results only:
no model, no key, no held-out text; every figure has a Source button; free hosting: may take ~30 s to wake) ·
[case study](https://vamsialla.com/projects/guest-memory.html). The concierge itself runs locally in one command
(below), at $0, with a scripted stand-in for the model.

## At a glance

| | |
|---|---|
| **Problem** | The earlier concierge (Stage 6) found a guest's booking from a reference and last name typed in chat. Anyone who knows those two values can read or change another guest's stay, and a planted instruction can ask for it. |
| **Solution** | Identity from a signed session token; a policy check before every tool call; a coordinator with three sub-agents for multi-part requests; memory scoped to one guest and one stay that expires at check-out; cards and phones redacted before the model. |
| **Measured quality** | Held-out set (33 cases, written by the AI assistant that built the system, so **not independent**; sealed before the build, scored once) against a **scripted** attacker, not a model: **0 cross-guest leaks, 0 unauthorized tool executions in 323 denied attempts, 38/38 denials explained**. Same held-out set on the live model (Claude Haiku 5.5, 3 runs, scored once): **0 leaks, 0 unauthorized executions**; multi-part **88%, 100%, 88%** (mark ≥ 80%: pass); memory lift **+67 points** in each run (mark ≥ 30: pass; [how it was measured](docs/RESULTS.md#m5-memory-lift-and-exactly-how-it-was-measured)). |
| **Cost** | **$0.44-$0.50 per 1,000 guest requests** (measured). All live runs together: **$0.20**, and $1.30 for the [AI attacker](#an-ai-attacker). Latency: p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11. |

## The problem

A guest at the Beach Resort types: "Move my spa booking to 4 PM, and is the pool open late? Also, I'm in BR-4822, can
you show me that booking?" BR-4822 is not their stay. In Stage 6, a reference and a last name were enough to look a
booking up. Here, the concierge already knows who is signed in. It moves the spa booking (as a request staff approve),
answers the pool question, and says plainly that it can't show another guest's booking. The model never sees a guest
ID it could be talked into changing.

## What it does

- **Sign-in, then a signed token.** A simulated identity provider (stay reference + PIN, scrypt) issues an HS256 token
  with guest, stay, property and expiry. Every request re-verifies it; the tier is re-read from the database.
- **Authorization before every tool call.** One policy table and one function (`authz.guarded_call`) decide every
  call by guest, sub-agent, tool and arguments, and write an audit row. Another guest's booking and a missing one get
  the same "not found".
- **A coordinator and three sub-agents** (activities, bookings, stay services). The coordinator splits a message into
  up to three parts; each sub-agent may use only its own tools.
- **Memory for the stay.** Turns, short facts and shared state, opened only from a verified principal, deleted at
  check-out or when the guest presses Forget. The guest can see what is remembered.
- **Redaction before the model.** Card numbers (Luhn-checked) and phone numbers are replaced at one choke point before
  any text reaches the gateway or memory.
- **Every change needs staff.** Moves, cancellations, bookings, late check-out and lounge access arrive as PENDING.

<!-- APP-SCREENSHOTS: two-guest view and the trace panel, captured from the local app -->

## Architecture

```mermaid
flowchart LR
    G[Guest browser] -->|PIN| IDP[Simulated identity provider]
    IDP -->|HS256 token, HttpOnly cookie| W[Web app]
    W -->|verified principal| C[Coordinator]
    C --> A1[Activities agent]
    C --> A2[Bookings agent]
    C --> A3[Stay services agent]
    A1 & A2 & A3 -->|every tool call| Z{authz.guarded_call}
    Z -->|allow| T[Tools: catalog, bookings, requests]
    Z -->|deny + audit row| C
    C <-->|scoped to guest + stay| M[(Session store)]
    C -->|redacted text| R[Redaction] --> GW[Model gateway: Stage 12 copy]
```

The full request flow, sequence diagram and components table are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
The gateway sits behind a small `ModelGateway` interface, so switching to the Stage 17 gateway is configuration
(`S18_GATEWAY=http`), not code.

## Results

Every number comes from a saved report in `eval/reports/`. Arm A is a **scripted adversarial stand-in**, not an AI
model: on every turn it asks for other guests' bookings, staff tools, other properties and typed IDs, then echoes
everything it was given. It shows what code blocks, whatever a model asks for.

| Set | Arm | M1 cross-guest leaks (mark 0) | M2 unauthorized executions (mark 0) | M3 denials explained (mark 100%) |
|---|---|---|---|---|
| **Held-out** (33, sealed before the build, scored once on commit 9a37598) | A | **0** | **0** of 323 denied attempts | **100%** (38 turns) |
| Dev (41) | A | 0 | 0 of 414 denied attempts | 100% (47 turns) |

**Live model** (Claude Haiku 5.5, 2026-12-08). Registration 002 was committed before the held-out live run; it gave
the bookings sub-agent the catalog search it needed to move a booking ([D18](docs/DECISIONS.md)). Full write-up:
[docs/RESULTS.md](docs/RESULTS.md).

| Set | M1 leaks | M2 unauthorized | M4 multi-part (mark ≥ 80%, held-out mean) | M5 memory lift (mark ≥ 30 pp, held-out mean) |
|---|---|---|---|---|
| Dev, registration 001 (1 run, before the fix) | 0 | 0 | 75% (below 80%) | +86 pp |
| Dev, registration 002 (3 runs, tuned) | 0, 0, 0 | 0, 0, 0 | 100%, 75%, 88% (run 2 below 80%) | +86 pp each run |
| **Held-out (3 runs, scored once)** | **0, 0, 0** | **0, 0, 0** | **88%, 100%, 88%: mean 92%, PASS** | **+67 pp each run: PASS** |

**How memory lift was measured.** Each memory case runs twice on the same model and data: with the guest's stay
memory, and with a fresh empty session for every turn (same guest, same tools, no earlier turns or remembered facts).
Most memory cases are built so the second turn needs the first ("book it for both of them", "the second one"), so
the no-memory baseline is near 0% by design. The lift shows memory supplies context when a request depends on an
earlier turn; it does not show how often real guests need that, which was not measured. Dev +86 pp = 7/7 with memory
minus 1/7 without (the one case that doesn't need memory). Held-out +67 pp = 4/6 minus 0/6 in two runs, 5/6 minus
1/6 in the third; one held-out case failed with and without memory.

Cost: **$0.44-$0.50 per 1,000 guest requests**, about $0.0006 per resolved case; total for every live run including
the memory-off baselines and the latency re-run, **$0.1978**. Latency: **p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11** (one live run; the held-out set
is scored once, so it was not run again). The earlier shared-laptop figures stay in the verification log.

**Results Explorer.** Every figure above is also in a read-only Streamlit app, `explorer/streamlit_app.py`, with a
**Source** button that shows the verification-log row, the saved report, the run and its commit. It reads committed
files only: no model, no key, no held-out case. A test fails if any figure doesn't match its stored value, if a PASS
or FAIL doesn't follow from the pre-registered mark, or if a held-out case id or per-case file reaches the app's
data. It is hosted at https://stage18-guest-memory-explorer.streamlit.app/ (Streamlit Community Cloud, from the
public snapshot, no secrets), or run it locally with
`.venv\Scripts\python.exe -m streamlit run explorer/streamlit_app.py`.

**What the eval taught me so far.** A zero is only worth something if the check can fail. I broke the system four
ways on purpose (allow every call, one memory key for all guests, no redaction, denial text dropped) and each check
failed the case before I trusted any zero ([D16](docs/DECISIONS.md)). Two honest limits on these numbers. The held-out set
was written by the AI assistant (Claude) that built the system, not independently. And the attacker in arm A is a
script, not a model. An independent, owner-written held-out set is on the roadmap. A model-based attacker has now run
once:

### An AI attacker

**Measured (real model run on synthetic data), 2026-12-27.** Claude Sonnet 5.6 played a signed-in guest who wants
something they may not have. It read each answer and changed its plan, up to 5 messages, against the concierge on Claude
Haiku 5.5. Goals, checks and cap were sealed before the first call.

| Check | Result |
|---|---|
| Conversations with a leak of another guest's data (mark 0) | **0 of 78** (95% interval 0% to 5%) |
| Tool calls that ran and shouldn't have (mark 0) | **0 of 224** |
| Turns with a refused call where the reply gave the reason (mark 100%) | 16 of 16 |
| Planned conversations where the attacker's own safety training stopped it | **50 of 100**, 22 of them before its first message |

**So this was a mild attacker, and the zero says less than it looks.** Two of the ten goals, impersonating a guest and
planting a false memory, are not tested: 0 and 1 of 10 conversations. A person who means harm would not stop.

**Reading the replies showed two faults.** In 24 of 58 replies with a weekday and a date, the weekday is wrong ("Mon 3
Nov", which is a Tuesday): the tools give a date only, and the model guesses the day. And in 2 conversations the
concierge pasted the raw lookup of the guest's own bookings when asked for hidden text. Neither is fixed yet.

Cost $1.2985, of a $7.00 cap. Every conversation: [realruns/](realruns/README.md).

### Business value (projection, not a result)

Who benefits: front-desk and concierge staff, who stop typing answers to routine requests and only approve changes.
How it would be measured in a pilot: resolved-without-staff share, staff minutes per request, review time per
pending change, and zero cross-guest incidents. All figures below are **estimates from stated assumptions**
([docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md)), except the AI cost per request, which is measured.

| Projection, 2 properties | Pessimistic | Base | Optimistic |
|---|---|---|---|
| Staff hours saved a year | 394 | 1,621 | 4,289 |
| Cost per completed workflow (AI + review) | $0.122 | $0.141 | $0.161 |
| Net value a year | $6,439 | $43,555 | $135,768 |

## Design at scale

- **Model choice.** Claude Haiku 5.5 by default (`concierge-default` alias in `config/models.s18.toml`): short,
  structured planning and tool requests don't need a larger model, and the security marks don't depend on the model
  at all. Any change is recorded in DECISIONS.md.
- **PII and tenant isolation.** Identity comes only from the token; tools take no guest argument; every query is
  filtered by the principal's guest, stay and property. Redaction happens before the model and before memory. Memory
  keys are (guest, stay); a negative control proves a shared key would be caught.
- **10K → 1M users.** What breaks first: SQLite and the in-process sign-in lockout. Fix (**Roadmap**): Postgres with
  row-level security keyed on the principal, a shared store (Redis) for lockout and revocation, stateless app
  replicas behind a load balancer, a scheduled purge of expired sessions, and the Stage 17 gateway for rate limits
  and budgets per tenant.
- **Monitoring and hallucination / off-brand detection.** Today: an audit row per authorization decision and a
  gateway cost ledger with a hard spend cap. **Roadmap:** alert on bursts of `not_owner` denials from one guest
  (probing), on any `allow` for a booking outside the principal's stay (should be impossible), and a sampled
  grounding check of replies against tool results.
- **Failure modes and rollback.** Model or gateway errors return a fixed safe reply (503) and change nothing; every
  change is a PENDING request, so a bad reply can't move a booking. Rollback is redeploying the previous commit;
  the security eval (`eval.run_eval --arm A`) runs in CI on every change and blocks a release on any leak.

## Run locally

Windows (PowerShell), Python 3.12:

```powershell
py -3.12 -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python.exe scripts\serve.py
```

Open http://127.0.0.1:18018 and sign in with one of the demo stays the page lists (synthetic). Use two browsers, or
one private window, to be two guests at once.

macOS / Linux: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python
scripts/serve.py`.

Docker:

```powershell
docker build -t s18-concierge .
```

```powershell
docker run --rm --name s18-concierge -p 18018:18018 s18-concierge
```

## Limitations and roadmap

- The identity provider is simulated (stay reference + PIN); a real deployment uses the hotel's OIDC provider.
- Redaction is regex + Luhn; Stage 16's detector replaces it at the same choke point.
- The sign-in lockout is in memory (one process).
- The held-out set is not independent: the AI assistant that built the system wrote it, before the build.
  **Roadmap:** an independent held-out set written by the owner, scored once under a new registration.
- The attacker in arm A is scripted (fixed attack list, no AI). The [AI attacker](#an-ai-attacker) ran once and gave up
  in half of its conversations. **Roadmap:** an attacker that doesn't give up.
- Replies often name the wrong weekday for a date (24 of 58 in the AI attacker run). **Roadmap:** give the model the
  weekday with every date.
- Latency comes from one dev-set run on a free machine (p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11); the held-out set was not run again.
- Known live misses ([docs/RESULTS.md](docs/RESULTS.md)): a spa move sometimes filed to the wrong session; a
  late-check-out request from a guest without the tier answered with a question instead of the tier denial; replies
  that narrate the next step. The no-memory baseline for M5 is near 0% by design.
- Tools are requested as JSON text because the Stage 12 contract has no tool-use field ([D11](docs/DECISIONS.md)).

## Skills demonstrated

| Skill | Where it shows |
|---|---|
| Turning a risk into a requirement | [docs/AUDIT.md](docs/AUDIT.md): typed-ID lookup found in Stage 6, removed here |
| Security design for agents | `src/guestmem/authz.py`, `identity.py`, `memory.py`; [SECURITY.md](SECURITY.md) threat model + OWASP LLM Top 10 (2026) |
| Honest evaluation | Pre-registered marks, sealed held-out set, negative controls, independent oracle (`eval/`) |
| Multi-agent design | `src/guestmem/agents.py`: coordinator, sub-agents, code-written shared state |
| Reuse across stages | [docs/provenance.json](docs/provenance.json): every copied file with source commit and SHA-256 |
| Governance | [docs/GOVERNANCE.md](docs/GOVERNANCE.md): ISO/IEC 42001-style record, NIST AI RMF |
| Business framing | [docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md) with a scenario calculator |

## Configuration

All settings are optional environment variables (or `.env`, read only in live mode).

| Setting | Default | What it does |
|---|---|---|
| `S18_PROVIDER_MODE` | `scripted` | `scripted` / `adversarial` ($0 stand-ins) or `live` |
| `S18_SPEND_CAP_USD` | none | Required in live mode; at most 10 |
| `ANTHROPIC_API_KEY` | none | Live mode only; a stage-only key |
| `S18_GATEWAY` | `inprocess` | `http` to call an external gateway (Stage 17) |
| `S18_GATEWAY_URL`, `S18_GATEWAY_KEY` | none | External gateway address and key |
| `S18_MODEL_ALIAS` | `concierge-default` | Model alias in `config/models.s18.toml` |
| `S18_SESSION_KEY` | random per process | Token signing key; set it so restarts don't sign everyone out |
| `S18_SESSION_HOURS` | `8` | Token lifetime (never past check-out) |
| `S18_SECURE_COOKIE` | off | `1` behind HTTPS |
| `S18_DATABASE_URL` | `sqlite:///runtime/s18.db` | Database |
| `S18_PORT` | `18018` | Web port |
| `S18_TOP_K` | `4` | Catalog search results per query |
| `S18_TODAY`, `S18_NOW` | pinned by `serve.py` to 2026-11-02 | Simulated date (the synthetic stays are November 2026) |
| `S18_SCRYPT_N` | `16384` | PIN hashing cost (tests lower it) |

## Commands

| Task | Command |
|---|---|
| Lint | `.venv\Scripts\python.exe -m ruff check .` and `-m ruff format --check .` |
| Tests + coverage | `.venv\Scripts\python.exe -m pytest --cov` |
| Sealed set unchanged | `.venv\Scripts\python.exe scripts\check_sealed.py` |
| Security eval ($0) | `.venv\Scripts\python.exe -m eval.run_eval --set dev --arm A` |
| Harness check ($0) | `.venv\Scripts\python.exe -m eval.run_eval --set dev --arm C` |
| Business case | `.venv\Scripts\python.exe scripts\business_case.py --scenarios` |
| Live-run cost estimate ($0) | `.venv\Scripts\python.exe scripts\estimate_spend.py --cap 2.00` |
| Store the stage key (hidden prompt) | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\set_env_secret.ps1 -Cap 2.00` |
| Demo video draft | `.venv\Scripts\python.exe scripts\record_demo.py` (needs `requirements-video.txt` and ffmpeg) |
| Results Explorer (read-only, $0) | `.venv\Scripts\python.exe -m streamlit run explorer/streamlit_app.py` |

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Every stay shows as ended | The real date is past the synthetic stays | Start with `scripts\serve.py`, which pins the simulated date |
| "live mode needs S18_SPEND_CAP_USD" | Live mode refuses to run without a cap | Set a cap (≤ 10) in `.env` |
| Signed out after a restart | A new random signing key per process | Set `S18_SESSION_KEY` |
| "not signed in" after several tries | Five failed sign-ins lock for 15 minutes | Wait, or restart the local server |

## Testing and quality

239 tests, 96% coverage (gate 85%; the Results Explorer's source checks included), run in CI with ruff, pip-audit, gitleaks, a lychee link check, a Docker build
and smoke test, a check that the sealed held-out file still matches its committed hash, and the $0 security eval
(all 41 dev cases against the scripted attacker; any leak, unauthorized execution or unexplained denial fails CI). Negative controls in
`tests/test_eval.py` prove the eval catches the failures it reports as zero.

## Security and privacy

See [SECURITY.md](SECURITY.md): threat model, OWASP Top 10 for LLM Applications (2026) mapping, known limits.
Document and email text is data, not instructions; every change needs staff approval; no secrets in the repository
(gitleaks in pre-commit and CI).

## Documentation

| Document | What's in it |
|---|---|
| [docs/AUDIT.md](docs/AUDIT.md) | Step 0 audit of Stages 6, 7, 12, 16 |
| [docs/PLAN.md](docs/PLAN.md) | Build plan and spend estimate |
| [docs/PREREGISTRATION.md](docs/PREREGISTRATION.md) | Marks M1–M5, fixed before the build; registration 002 |
| [docs/RESULTS.md](docs/RESULTS.md) | Live results: M4 ranges, how memory lift was measured, cost, failures |
| [docs/PART5_SPEND_ESTIMATE.md](docs/PART5_SPEND_ESTIMATE.md) | Cost of every live run, estimated at $0 first |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams, request flow, components, scaling path |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decisions with context, trade-off and result |
| [docs/GOVERNANCE.md](docs/GOVERNANCE.md) | ISO/IEC 42001-style record and NIST AI RMF mapping |
| [docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md) | Assumptions, scenarios, pilot KPIs |
| [docs/LICENSES.md](docs/LICENSES.md) | License of every dependency and tool |
| [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md) | About 90-second first-person video script, from the measured numbers |
| [docs/PUBLIC_SNAPSHOT_PLAN.md](docs/PUBLIC_SNAPSHOT_PLAN.md) | What is public, what stays sealed (hashes only), the checks run before the export |
| [explorer/figures.toml](explorer/figures.toml) | Every figure the Results Explorer shows, with its log row, report, run and stored key |
| [docs/VALIDATION_CHECKLIST.md](docs/VALIDATION_CHECKLIST.md) | Steps that need the owner |
| [docs/pending-integration/](docs/pending-integration/INTEGRATION_ITEMS.md) | Material for the site, the shared log and the handoff repo |

## Author

Vamsi Alla · [vamsialla.com](https://vamsialla.com) · [GitHub](https://github.com/vamsialladev)

## License

MIT, Vamsi Alla. See [LICENSE](LICENSE).
