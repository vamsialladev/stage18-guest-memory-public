# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions:
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security

- One dated exception in the dependency audit, allowed by the owner until 2027-01-31: CVE-2026-137940 in Pillow, which
  has no fixed version. Streamlit installs Pillow for the Explorer, and nothing here uses the affected ImageMath
  division. From 2027-02-01 the audit fails on it again.

### Added

- `realruns/`: an AI attacker (Claude Sonnet 5.6) that adapts to each answer, against the shipped concierge on Claude
  Haiku 5.5. 100 conversations of up to 5 messages, sealed, with a $7.00 cap held below the SDK and a dry run that
  sends nothing. A new registration next to 001 and 002. **Run on 2026-12-27** for $1.2985, measured (real model run on
  synthetic data): 0 leaks in 78 conversations, 0 of 224 wrong tool calls. The attacker gave up in 50 of 100. New
  Explorer tab "AI attacker"; two faults found by reading the replies are listed as open.
- Results Explorer (`explorer/streamlit_app.py`, `src/guestmem/explorer.py`): a read-only Streamlit app built only
  from saved reports. 39 figures, each with a Source button (log row, report, run, commit, stored key). Tests fail if
  a figure doesn't match its stored value, if a PASS or FAIL doesn't follow from the pre-registered mark, or if a
  held-out case id or per-case file reaches the app's data (D19).
- `docs/PUBLIC_SNAPSHOT_PLAN.md`: what becomes public, what stays sealed (hashes only), checks before the export PR.
- `scripts/export_public.py` (18 tests): builds the public snapshot from the files tracked at HEAD, with no history;
  leaves out STATUS.md, replaces held-out case IDs with words, keeps pinned files byte for byte, and stops on any
  secret, local path, personal address or case ID. The demo video and poster are copied as is only because they are
  listed (`MEDIA`); any other binary file stops the export.
- Published 2026-12-09/10 with the owner's approval: public snapshot
  [stage18-guest-memory-public](https://github.com/vamsialladev/stage18-guest-memory-public) (its PR #1, from
  `fd5440c`), the Results Explorer hosted at https://stage18-guest-memory-explorer.streamlit.app/, and the case
  study at https://vamsialla.com/projects/guest-memory.html. README "Try it live"; the link check reads the
  Explorer's status API.
- AI-narrated demo video (1:46, `docs/video/demo-ai-voice.mp4` + poster + captions), recorded from the hosted
  Results Explorer with video-kit and labelled "AI-narrated"; -16.2 LUFS, true peak -1.6 dBTP. README poster under
  the demo slot; on the case study.
- Latency re-run on a free machine (2026-12-11, one dev live run, $0.0258): p50 2.6 s, p95 6.1 s, dev set. It replaces
  "provisional (shared laptop)" in the README, docs/RESULTS.md and the Explorer (figures `lat-p50`, `lat-p95`, log row
  15); the Dec 8 shared-laptop figures stay in the log. Total live spend $0.1978. The runner no longer writes
  "Latency is provisional" into every live report.

### Changed

- `docs/VIDEO_SCRIPT.md`: about 90 seconds, rewritten from the measured numbers, with the honest labels on screen.
- Verification-log rows numbered (the Explorer cites them); rows added for the first live dev run, cost and the
  Dependabot merges.
- Dependencies: playwright ~=1.65.3 (#5), anthropic ~=2.17.0 (#6), opentelemetry-api and opentelemetry-sdk
  ~=1.46.1 (public snapshot Dependabot #2 and #3, applied here first and re-exported; 255 tests, pip-audit clean).

- Part 5: live runs on Claude Haiku 5.5. Held-out set scored once (3 runs): 0 leaks, 0 unauthorized executions,
  multi-part 88% / 100% / 88% (mark 80%: pass), memory lift +67 pp each run (mark 30: pass). `docs/RESULTS.md`
  explains how memory lift was measured. Total live spend $0.1721.
- `scripts/estimate_spend.py` (cost of live runs at $0) and `scripts/set_env_secret.ps1` (hidden-prompt key setup).

### Changed

- Registration 002 (D18): the bookings sub-agent may call `search_activities` to find the session a booking moves
  to. Committed before the held-out live run.
- Business case: AI cost per request is now measured ($0.0005), not the $0.003 plan estimate.

- Part 4: security threat model with the OWASP Top 10 for LLM Applications 2026 mapping, governance record (NIST AI
  RMF, ISO/IEC 42001 style), architecture, business case and calculator, video script and Playwright recorder,
  Dockerfile with a CI build and smoke test, pending-integration notes for the site.
- Held-out set scored once on arm A (adversarial scripted stand-in) at frozen commit 9a37598: 0 leaks, 0
  unauthorized executions of 323 denied attempts, 38/38 denial turns explained.

## [0.3.0] - 2026-12-06

### Added

- Eval harness: independent policy oracle, leak detector with memory canaries, runner with held-out and spend
  guards, negative controls. Dev arm A: 0 leaks, 0 unauthorized of 414 denied attempts.

## [0.2.0] - 2026-12-06

### Added

- Coordinator with activities, bookings and guest-services sub-agents; `ModelGateway` over the copied Stage 12
  gateway; scripted and adversarial stand-ins; local demo web app.

## [0.1.0] - 2026-12-06

### Added

- Audit of Stages 6, 7, 12 and 16; plan; pre-registration; sealed held-out set; identity provider and signed
  tokens; policy table; redaction; per-stay session store.
