# Public snapshot plan (followed 2026-12-09)

> **Done.** The owner approved publishing on 2026-12-09. The snapshot went out as a separate public repository,
> [stage18-guest-memory-public](https://github.com/vamsialladev/stage18-guest-memory-public), through its PR #1: one
> commit made by `scripts/export_public.py` from private commit `fd5440c`, with no history, instead of switching this
> repository to public. The seven checks below ran first; their results are in that PR. The owner hosted the Results
> Explorer at https://stage18-guest-memory-explorer.streamlit.app/ from the public repository. The text below is the
> plan as written while nothing was public.

> Simulated client and synthetic data. This repository stays **private** until the owner approves publishing. This
> plan says what would become public, what stays sealed, and the checks that must pass first. It costs $0: no model
> call, no key.

## What "public snapshot" means here

The repository is private today, and the sealed held-out set lives outside it
(`../stage18-guest-memory-sealed/`, never committed). The snapshot is the repository as it will be shown, made
public through one pull request (the export PR) and then a visibility switch by the owner. Sealed data appears
**only as hashes** and aggregate scores.

| Item | Public? | How it appears |
|---|---|---|
| Code, tests, dev cases (`eval/cases_dev.jsonl`), docs, CI | Yes | As committed |
| Held-out cases (33, sealed 2026-12-06) | **No** | SHA-256 only: `eval/heldout.sha256` (`9608f8c4...6648eb59`) |
| Registered files (pre-registration, dev cases, oracle, ...) | Yes | Plus their SHA-256 in `eval/pins.sha256` |
| Held-out scores | Yes | `summary.json` (aggregates) and `report.md` per held-out report folder |
| Held-out per-case results | **No** | Stay in `../stage18-guest-memory-sealed/reports/` |
| Which held-out run was used, and at which commit | Yes | `eval/reports/sealed-set-ledger.json` |
| Spend | Yes | `eval/reports/spend-ledger.json` (amounts, no keys) |
| `.env`, `runtime/`, local databases | **No** | Git-ignored; never committed (checked below) |
| Git history | Yes, unchanged | No rewrite and no force-push. If a check below fails on an old commit, stop and ask the owner; don't rewrite history |

The held-out `report.md` files list held-out case ids (for example which cases failed) but no case text. An id
without its text reveals nothing about the case; the owner decides whether to keep the ids or drop them in the export
PR. The Results Explorer never shows them (`snapshot_problems()`).

## Checks before the export PR is merged

All $0. Each one's output is saved and linked from the PR.

1. **gitleaks over the full history** (git mode, every commit, not only the working tree):
   `docker run --rm -v <repo>:/repo ghcr.io/gitleaks/gitleaks:v8.30.1 git /repo --redact --exit-code 1`.
2. **Sealed-text search over every commit:** a script kept in the sealed folder (never committed here) searches
   every commit of this repository for each held-out case's text and prints counts only. Must be 0 places.
3. **Hash check:** the sealed file's SHA-256 still equals `eval/heldout.sha256`; `scripts/check_sealed.py` passes
   (no held-out file in the tree; registered files match `eval/pins.sha256`).
4. **No forbidden paths in any commit:** `git log --all --name-only` shows no `.env`, `runtime/`, `*.db` or held-out
   case file (checked 2026-12-09 on 26 commits: none; only `.env.example`, hashes, summaries and reports).
5. **Explorer guards:** `tests/test_explorer.py` passes: every figure traces to its log row and saved report, and
   `snapshot_problems()` finds no held-out id, sealed source or per-case file in the app's data.
6. **Links:** remove the private-repository exclusion for `stage18-` from `lychee.toml`; the link check must pass.
7. **Labels in place:** README first screen and the Explorer say "simulated client engagement" and "synthetic
   data"; the held-out set is labelled as written by the AI assistant (not independent); the attacker as scripted;
   memory lift against a no-memory baseline that is near zero by design; latency provisional (until the re-run).

## The export PR (later, after the owner says "approve publishing")

1. Branch `release/public-snapshot` from `main`.
2. Remove "(private for now)" from the Explorer and README; point `lychee.toml` at the public repository.
3. Run the seven checks above; attach their outputs to the PR.
4. Merge on green (no force-push, no history rewrite).
5. The owner switches the repository to public on GitHub (a step that only the owner takes), turns on secret
   scanning, push protection and Dependabot alerts, and sets the About text, topics and website link.
6. Host the Explorer on Streamlit Community Cloud ($0, main file `explorer/streamlit_app.py`, Python 3.12, no
   secrets). Only after the owner's go-ahead, because it is a public URL.
7. The site case study PR (draft until then) gets its live links, then follows the site's own checks.

## What stays out of scope

- No new model runs. The latency re-run and the live video take need "machine is free", a new stage-only key and a
  spend approval (INTEGRATION_ITEMS I2, I10).
- The independent owner-written held-out set and the model-based attacker arm are roadmap items (I5, I13).
