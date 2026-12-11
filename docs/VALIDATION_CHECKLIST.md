# Validation checklist (needs the owner)

Steps that need money, a key, or a person. Simulated client and synthetic data.

| # | Step | Command or action | Done when |
|---|---|---|---|
| 1 | Approve live spend (cap $10) | Reply "approve the $10 cap" | Approval recorded in STATUS.md |
| 2 | Create a stage-only Anthropic key with its own spend limit in the provider console | Console → API keys → new key; Limits → set a monthly limit at or below $10 | Key exists; never pasted into chat |
| 3 | Put it in `.env` here | `ANTHROPIC_API_KEY=...` and `S18_SPEND_CAP_USD=10` (see `.env.example`) | `python -c "from guestmem import llm; llm.spend_cap_micro_usd()"` raises nothing |
| 4 | Say "machine is free" | | Done 2026-12-11: p50 2.6 s, p95 6.1 s, dev set, measured on a free machine on Dec 11 (log row 15) |
| 5 | Live dev runs | `python -m eval.run_eval --set dev --arm L --runs 3 --label live-dev` | Report saved; spend ledger updated |
| 6 | If prompts change after step 5 | Write registration 002 in `docs/PREREGISTRATION.md`, commit, freeze | New commit recorded |
| 7 | Held-out arm L, once | `python -m eval.run_eval --set heldout --arm L --runs 3 --label frozen-<commit>` | M1-M5 verdicts in the report |
| 8 | Business case with measured numbers | `python scripts/business_case.py --cost-per-request <measured> --resolved <measured>` | BUSINESS_CASE.md updated, still labelled projection |
| 9 | Record the video with the live model | `python scripts/record_demo.py --mode live --report <held-out report.md>` | Draft in `docs/video/draft/` reviewed |
| 10 | Record my own voice-over | `docs/VIDEO_SCRIPT.md` | Audio replaces any AI narration |
| 11 | Write an independent held-out set | The owner (not the AI assistant that built the system) writes 20+ cases | Registration 00x scores it once |
| 12 | Confirm the OWASP 2026 names on the official page | https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/ | SECURITY.md cites the official page |
