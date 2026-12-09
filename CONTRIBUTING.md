# Contributing

Private working repository for Stage 18 of a simulated client engagement (synthetic data).

## Workflow

- One branch and one pull request per part; merge only when every CI check is green.
- [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `feat:`, `fix:`, `test:`, `docs:`, `ci:`,
  `chore:`.
- Before every commit: `sh scripts/gitleaks_dir.sh` (secret scan) and `make check` (or the commands in the README).
- Never commit `.env`, keys, or any held-out case. Write file content with an editor, not shell heredocs.

## How to extend

| To add | Do this |
|---|---|
| A tool | Write it in `src/guestmem/tools.py` taking a `ToolContext` (never an identity argument); add a row to `authz.POLICY` (import fails without one) and to `eval/oracle.py`; add its signature to `tools.SIGNATURES` and the right sub-agent in `agents.AGENT_TOOLS`; tests in `tests/test_tools.py` and `tests/test_authz.py` |
| A sub-agent | Add it to `agents.AGENT_TOOLS` and `AGENT_JOBS` and to the policy rows of the tools it may use |
| An eval case | Dev cases only, in `eval/cases_dev.jsonl`; that file is pinned, so changing it is a new dated registration in `docs/PREREGISTRATION.md` and new pins |
| A redaction shape | `src/guestmem/redact.py` plus tests for text that must stay untouched (booking IDs, dates, prices) |
| A gateway | Implement `llm.ModelGateway.complete(system, messages, max_tokens, purpose)`; call `redact` first |
