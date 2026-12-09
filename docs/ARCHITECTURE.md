# Architecture

Simulated client engagement (fictional hotel group) with synthetic data. Local demo only.

## System

```mermaid
flowchart LR
    G[Guest browser] -- "stay ref + PIN" --> IDP["Simulated identity provider<br/>identity.login (scrypt PIN)"]
    IDP -- "signed token in HttpOnly cookie" --> G
    G -- "message + cookie + X-S18" --> WEB["web.py (FastAPI)"]
    WEB -- "identity.verify: signature, expiry,<br/>revocation, stay still open" --> P((Principal))
    P --> MEM["SessionStore.open(principal)<br/>turns · facts · shared state<br/>expires at check-out"]
    P --> CO[Coordinator]
    MEM <--> CO
    CO -- "plan" --> GW
    CO --> A1[activities] & A2[bookings] & A3[guest_services]
    A1 & A2 & A3 -- "JSON tool request" --> AZ["authz.guarded_call<br/>role · sub-agent · tier · ownership · property<br/>audit row"]
    AZ -- allowed --> T["tools.py<br/>(principal's stay only)"]
    T --> DB[(SQLite: activities, stays,<br/>bookings, requests PENDING)]
    AZ -- "denied: fixed message" --> CO
    A1 & A2 & A3 -- "prompt" --> GW["llm.ModelGateway<br/>redact.redact first"]
    GW --> S12["Stage 12 gateway copy<br/>budget · quota · router · cost ledger"]
    S12 --> M{{"Claude Haiku 5.5 (live)<br/>or scripted stand-ins ($0)"}}
```

## One request

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as web.py
    participant I as identity
    participant S as SessionStore
    participant C as Coordinator
    participant G as Gateway (redacts)
    participant Z as authz
    participant T as tools
    B->>W: POST /api/chat {message} + cookie + X-S18
    W->>I: verify(token)
    I-->>W: Principal (guest, stay, property, tier)
    W->>S: open(principal)
    W->>C: handle(session, message)
    C->>G: planner prompt (this guest's context only)
    G-->>C: {"parts": [...], "remember": [...]}
    loop each part (max 3), each step (max 4)
        C->>G: sub-agent prompt + tool results so far
        G-->>C: {"tool": ..., "args": ...} or {"answer": ...}
        C->>Z: guarded_call(principal, agent, tool, args)
        Z->>T: run (only if allowed)
        Z-->>C: result or denial (as data)
    end
    C->>C: join answers, append denial messages, write shared state
    C->>S: add turns
    W-->>B: reply + trace (agents, tools, decisions; no arguments)
```

## Steps

1. The guest signs in with a stay reference and PIN. The simulated identity provider checks the scrypt hash and
   issues an HS256 token (issuer, audience, guest, stay, property, tier, role, expiry no later than 11:00 on the
   check-out date, token ID). The browser keeps it in an HttpOnly, SameSite=Strict cookie.
2. Every call verifies the token and builds the `Principal`. The tier is re-read from the database. Revoked token
   IDs (sign-out) are refused.
3. The session store opens the guest's memory for this stay from the principal only (key = hash of guest and stay).
4. The coordinator asks the model to plan the message into parts. Code drops unknown sub-agents and empty parts.
5. Each sub-agent asks for tools as JSON. `authz.guarded_call` checks the policy table and ownership, writes an
   audit row, and runs the tool or returns a fixed denial message. The model never runs anything.
6. Code joins the answers, appends any denial message the answer left out, writes shared state from tool results
   and stores the turn. Every text is redacted before the gateway and before the store.

## Components

| Component | File | Job |
|---|---|---|
| Identity | `src/guestmem/identity.py` | Simulated IdP, token issue / verify / revoke, PIN hashing |
| Policy | `src/guestmem/authz.py` | One table: tool → sub-agents, roles, minimum tier; ownership and property checks; audit |
| Tools | `src/guestmem/tools.py` | Activities, bookings, stay services; every change is a PENDING request |
| Memory | `src/guestmem/memory.py` | Per guest and stay; turns, facts, shared state; expiry, purge, forget |
| Redaction | `src/guestmem/redact.py` | Cards (Luhn), phones, emails → placeholders |
| Agents | `src/guestmem/agents.py` | Planner, three sub-agents, JSON protocol, reply composition |
| Model interface | `src/guestmem/llm.py` | `ModelGateway`; Stage 12 copy in-process or contract v1 over HTTP |
| Gateway copy | `src/aiplatform/` | Stage 12 (efd713d), verbatim: budgets, quotas, routing, cost ledger |
| Stand-ins | `src/guestmem/providers.py` | Scripted and adversarial doubles for $0 tests and the security arm |
| Web | `src/guestmem/web.py`, `static/` | Local demo app |
| Eval | `eval/` | Oracle, leak detector, harness, metrics, runner |

## Scaling path (Roadmap: nothing below is built)

| At | What breaks first | Change |
|---|---|---|
| One hotel, real guests | Simulated sign-in | OIDC from the hotel's guest app or PMS; same token checks |
| Several properties | SQLite, in-memory sign-in lock | Postgres with row-level security on stay; Redis for locks and rate limits |
| 10k guests a day | Model latency and cost per multi-part message | Parallel parts; cache the FAQ answers; a smaller planner prompt |
| Many hotel groups | Tenant isolation | Tenant ID in the token and in every key; per-tenant budgets in the gateway (Stage 12 already has tenants) |
| Gateway switch | Contract v1 only | `S18_GATEWAY=http` for any contract v1 gateway; one more adapter if Stage 17 changes the contract |
