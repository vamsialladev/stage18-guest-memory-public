# Integration items

Things outside this repository, or waiting for the owner. Nothing here has been done to the site, other repos or
shared files (the brief says to work only in this repository).

| # | Item | Where | Waits for |
|---|---|---|---|
| I1 | **Switch to the Stage 17 gateway.** Set `S18_GATEWAY=http`, `S18_GATEWAY_URL`, `S18_GATEWAY_KEY`; if Stage 17 doesn't serve contract v1, add one class in `src/guestmem/llm.py` implementing `ModelGateway` | This repo | Stage 17 being ready |
| I2 | **Re-run provisional latency** on a free machine (all p50 / p95 numbers are provisional) | This repo | "machine is free", a new stage-only key (the 2026-12-08 key was deleted) and a spend approval |
| I3 | ~~Live dev runs, then held-out arm L once~~ **Done 2026-12-08** ($0.1721; docs/RESULTS.md). Still open: the live video take (estimate $0.01-$0.04) | This repo | Video only |
| I4 | Replace regex redaction with Stage 16's detector at the same choke point (`llm._clean`, memory writes) | This repo | Stage 16 finished |
| I5 | **Roadmap:** an independent held-out set written by the owner (the current one was written by the AI assistant that built the system), scored once under a new registration | This repo | Owner |
| I6 | Confirm the OWASP LLM Top 10 2026 names on the official page and cite it in SECURITY.md | This repo | Owner or next session |
| I7 | Case study page, project card, `data/projects.json` entry, link preview image. **Done 2026-12-10:** site PR #56 merged (21285ee); https://vamsialla.com/projects/guest-memory.html live with its card, projects.json entry ("Live demo"), preview image and links. AI-narrated demo video (1:46, from the hosted Explorer) added 2026-12-10 (site PR #60) | Portfolio site | Done |
| I14 | Results Explorer hosting on Streamlit Community Cloud ($0, `explorer/streamlit_app.py`, no secrets) and the public snapshot (docs/PUBLIC_SNAPSHOT_PLAN.md). **Done:** stage18-guest-memory-public PR #1 (2026-12-09); Explorer hosted by the owner (2026-12-10) | This repo | Done |
| I8 | Verification log rows (see `VERIFICATION_LOG_ROWS.md`) | Shared verification log | Owner |
| I9 | Handoff notes into the handoff repo (see `HANDOFF_NOTES.md`) | `hotel-ai-handoff` | Owner |
| I10 | Video: re-record with the live model, then my own voice (docs/VIDEO_SCRIPT.md) | This repo | The same new key and approval as I2 |
| I11 | Real identity provider (OIDC from the guest app) instead of the simulated one | Roadmap | A real client |
| I12 | Shared store for the sign-in lockout (one process today) | Roadmap | Deployment |
| I13 | **Roadmap:** a model-based attacker arm (a model writes its own injections and probes; arm A today is a fixed script) | This repo | Spend approval |
