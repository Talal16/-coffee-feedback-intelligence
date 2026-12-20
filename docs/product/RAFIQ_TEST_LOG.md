# Rafiq test log — integrated head, 2026-12-20

Head: `feat/rafiq-hub-experience` = main + #101 + #102 + #103 (`integration/rafiq-head`) + the stacked feature
branches below. Nothing merged or deployed.

## Automated, run here

| What | Result |
| --- | --- |
| Full pytest on the integrated head (with live R&D search and the Claude Code validator enabled) | 546 passed, 8 skipped (PostgreSQL-only suites, run separately below) |
| PostgreSQL 16 suites (`CFI_TEST_POSTGRES_URL`, disposable `cfi_test`) | 8 passed |
| Alembic upgrade to `0033` on SQLite and PostgreSQL 16; downgrade of 0032/0033 on SQLite | OK. `alembic check` reports only pre-existing index drift (qr_targets, webhook, WhatsApp), none for growth tables |
| Growth upserts, contributor guard, rate buckets and purge on PostgreSQL 16 (smoke) | OK |
| `ruff check .`, `scripts/check_attribution.py`, `scripts/build_rafiq_identity.py --check`, `scripts/build_plugins.py --check` | All pass |
| Core journey E2E (`tests/test_core_journey_e2e.py`): Excel → installed X-Ray → R&D search/verify/cards → public MCP cards → owner approval → aggregate growth counts → package checksum | Pass |
| Feedback Intelligence E2E (`tests/test_feedback_intelligence_e2e.py`): Arabic, Egyptian Arabic, English, CSV, Excel, pasted text, missing ratings, duplicates, empty, insufficient evidence, prompt injection, permission | 8 pass |
| R&D (`tests/test_rafiq_rd_research.py`): grading, flags, fallback, offline honesty, DOI verification, card rules | 13 pass + live OpenAlex/Crossref search and DOI check pass |
| MCP Apps cards: protocol and isolation (9), real browser in a minimal MCP Apps host (4: handshake, render, size, logo `ui/open-link`, 380 px) | Pass |
| Growth Intelligence (30): schema, dedup, aggregation, windows, units/sources, cohort and distinct-business suppression, complementary suppression, origin allowlist, minute/day caps, founder auth and rate limit, retention, no text or tenant id | Pass |
| Identity (11) and manager routing (3) | Pass |
| Plugin package (5) incl. `claude plugin validate` for plugin and marketplace (Claude Code 2.1.353) | Pass |
| Hub (45): links, attribution, no third-party code, honest platform chooser, optional disclosed counter | Pass; 26 pages render at 390 px without overflow or console errors |

## Manual, run here with real CLIs

- Claude Code 2.1.353: marketplace add (local), install `rafiq-feedback-intelligence@rafiq` (v1.0.0, enabled), run the
  installed X-Ray, uninstall. Observation: the cached copy stays on disk after uninstall.
- Codex CLI 0.179.0: marketplace add, list, install (v1.0.0, 3 skills), remove (cache cleaned).

## Added for 1.0.0-rc.1 (after the code review fixes)

- Full pytest on the RC head: 552 passed, 9 skipped (8 PostgreSQL suites run separately: 8 passed; 1 opt-in live test).

- Dashboard browser E2E (`scripts/run_e2e.py`, Playwright Chromium): 16 passed.
- Install from GitHub at the branch: Claude Code (`#feat/rafiq-hub-experience`) and Codex (`--ref`): both 1.0.0-rc.1.
- Claude Code upgrade rc.1 → rc.2 from a local marketplace copy: pass.
- Owner test file `examples/owner-test/feedback.xlsx`: X-Ray finds staff (9 of 11 planted), cleanliness (6),
  price (4) and the student-offer request; the script itself takes under 0.1 s.

## Needs manual testing on the platforms (owner)

- New conversation in Claude Code, Codex, ChatGPT desktop, Claude apps and Antigravity: automatic skill pick vs
  explicit invocation, identity header, honest announcements, attribution (checklist in `RAFIQ_DISTRIBUTION.md`).
- MCP Apps cards inside ChatGPT and Claude (needs deployment approval; steps in `RAFIQ_MCP_APPS.md`).
- First useful result in five minutes: a release target, not measured.
