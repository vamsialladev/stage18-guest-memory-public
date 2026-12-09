# Licenses

Checked 2026-12-06 from each installed package's metadata (`License-Expression`, `License` or classifiers). The
CI tools (gitleaks, lychee) from their repositories' LICENSE files as recorded in earlier stages.
The question for each: does it allow use in a public portfolio (showing and publishing the code and a demo)?
Every license below is permissive and allows it, with the copyright notice kept.

## Runtime (requirements.txt)

| Package | License | Used for | Portfolio use |
|---|---|---|---|
| anthropic | Apache-2.0 | The copied Stage 12 gateway's live provider; live mode only | Yes |
| fastapi | MIT | The demo web app | Yes |
| pydantic | MIT | Request bodies (via FastAPI) and the Stage 12 copy | Yes |
| uvicorn | BSD-3-Clause | Local server for the demo | Yes |
| opentelemetry-api, opentelemetry-sdk | Apache-2.0 | Traces in the copied Stage 12 gateway (no prompt text) | Yes |
| sqlalchemy | MIT | Database access (SQLite locally) | Yes |
| rank-bm25 | Apache-2.0 | FAQ search, from Stage 6 | Yes |
| python-dotenv | BSD-3-Clause | Reading `.env` (live mode only) | Yes |
| streamlit | Apache-2.0 | The read-only Results Explorer (`explorer/requirements.txt`) | Yes |

## Development and CI (requirements-dev.txt and workflows)

| Tool | License | Used for | Portfolio use |
|---|---|---|---|
| pytest, pytest-cov | MIT | Tests and coverage | Yes |
| ruff | MIT | Lint and format | Yes |
| pip-audit | Apache-2.0 | Dependency vulnerability check | Yes |
| httpx | BSD-3-Clause | FastAPI's test client | Yes |
| gitleaks (Docker image v8.30.1) | MIT | Secret scan before each commit and in CI | Yes |
| lychee (GitHub Action) | Apache-2.0 / MIT | Link check in CI | Yes |

## Models and data

| Item | License or terms | Notes |
|---|---|---|
| Claude Haiku 5.5 (live arm, after approval) | Anthropic commercial terms | Called through the API; outputs may be shown in the portfolio. No model weights are used or shipped |
| Scripted stand-ins (`providers.py`) | This repository (MIT) | Rule-based test doubles, not models |
| Activity schedule, guests, bookings, FAQ documents | This repository (MIT) | Synthetic, written for the simulated hotel group (Stage 6 origin); no real people or places |

## Code copied from earlier stages

Stage 6 (`resort-activities-concierge` at 711803c) and Stage 12 (`stage12-ai-platform` at efd713d) are the owner's
own repositories under MIT. `docs/provenance.json` lists every copied file with its source commit and hash.

No open model, open dataset or other third-party content is used. If one is added later, it is listed here with
its license before it is used.
