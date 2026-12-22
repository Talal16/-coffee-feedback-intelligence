# CFI Project Handover

## 2026-12-22 · Review rating source mix

- Branch [review/qr-controls](https://github.com/Talal16/-coffee-feedback-intelligence/tree/review/qr-controls), parent 40be97f. The two new tests in tests/test_action_measurement.py failed on the parent. Raw ratings rose by 0.8 despite a one-star decline within both synthetic channels.
- cfi/services/action_measurement.py holds source weights at the pre-action shares of validated numeric ratings. It returns review_source_mix for missing/new sources, sparse samples or a changed direction (including the neutral band). The existing ten-rating minimum per period now applies within each source for this check. This conservative pilot choice may suppress signals for low-volume sources. Compare at the source label level only. Composition within a source, open observation windows, case linkage and causal attribution remain unresolved.
- cfi/services/mcp_server.py and apps/dashboard/src/{ActionLoopPanel.tsx,i18n.ts} expose the diagnostic without returning source names. cfi/services/demo_seed.py, tests/test_demo_seed.py and docs/DEMO.md now distinguish a higher raw average from sufficient evidence. The seeded issue's separate demonstration outcome is hand-selected and cannot verify this diagnostic.
- Targeted python -m pytest -q tests/test_demo_seed.py tests/test_action_measurement.py passed 12. Full python -m pytest -q -rs on isolated PostgreSQL and Chromium passed 589 with one opt-in network test skipped and two existing warnings. Ruff, attribution, and npm run build in apps/dashboard passed. No remote CI, PR or deployment claimed. Review the warning and new status with dashboard and API consumers in staging first. Roll back these changes together if necessary. No schema change.

## 2026-12-22 · Branch outcome measurement

- [review/qr-controls](https://github.com/Talal16/-coffee-feedback-intelligence/tree/review/qr-controls) follows published branch commit 62df0f7. No PR, deployment, or remote CI claimed.
- A failing regression reproduced a branch rating increase inferred from one numeric rating among ten validated observations. In cfi/services/action_measurement.py count still covers all validated rows and rated_count now gates both averages at ten numeric ratings per side. apps/dashboard/src/ActionLoopPanel.tsx and i18n.ts label both counts and describe a branch-wide association. tests/test_action_measurement.py covers partial and sufficient samples.
- python -m pytest -q tests/test_action_measurement.py passed 6 tests. Full python -m pytest -q -rs with isolated PostgreSQL passed 587, one opt-in network test skipped, two warnings as below. npm run build in apps/dashboard passed. Verify the rendered panel in staging with an owner before rollout. The count threshold is an operational minimum. Check selection bias, source mix, complete windows and the specific issue KPI separately.

## 2026-12-22 · Branch review

- Branch `review/qr-controls`, base [33876b6](https://github.com/Talal16/-coffee-feedback-intelligence/commit/33876b6d044e077475198c5f2e9d1ae3e62691fc). Prepared for branch review. No merge, deployment or live owner connection. The GitHub workflow query returned no runs for that SHA. [Production checks](https://github.com/Talal16/-coffee-feedback-intelligence/issues/5) remain open.
- `cfi/api/routes/qr.py` and `tests/test_qr_catalog_validation.py` cover authorized target pause, listing, resume, retention, inactive catalog and tenant scope. Documented in `docs/product/QR_FEEDBACK.md` and `docs/IMPLEMENTATION_STATUS.md`.
- `cfi/services/rate_limit.py` isolates counters by tenant as well as scope and client. `tests/test_public_rate_limit.py` and `tests/test_qr_rate_limit_api.py` pin the minute in tests and exercise rollover. New bucket keys reset counts once during rollout. Old buckets age out via existing cleanup. Coordinate the switch across instances. The baseline run failed one wall-clock-sensitive assertion.
- Added `.gitattributes` for plugin source and generated files. A staged checkout with `git -c core.autocrlf=true checkout-index -a --prefix=<empty-dir>/` passed `python scripts/build_plugins.py --check` and the X-Ray script checksum check on Linux. Windows itself was not run.
- Local Python 3.12, isolated PostgreSQL 16.2 cfi_test, Chromium and Claude Code 2.1.355. `python -m pytest -q -rs` passed 586 with one opt-in skip and two warnings (TestClient and test JWT key). `RAFIQ_LIVE_RESEARCH=1 python -m pytest -q tests/test_rafiq_rd_research.py::test_live_search_and_verify` passed separately. `ruff check .` and `python scripts/check_attribution.py` passed. External research used a generic query only.
- Next review the QR portal pause behavior with an owner, the dashboard control and rollout timing before any deployment. Confirm owner authorization and source terms before live collection.

## Prior handover

**Last updated:** 2026-12-18
**Repository:** https://github.com/Talal16/-coffee-feedback-intelligence  
**Handover branch:** `main`  
**Base branch:** `main`  
**Latest merged commit:** `fef40a0` (feat: add CFI sprint board and Business Analyst setup)
**Status:** PRs #6–#20 are merged into `main`, including PR #14 (merged 2026-12-04 23:34 UTC). CI on the PR #14 merge commit `fef40a0` passed; PR #20 CI passed 6/6 and PR #19 current-head CI passed 7/7. No production deployment or live Railway provisioning was performed.

## Owner connection journey (2026-12-21, branch `feat/owner-connect-journey` on `217fe36`, local only)

- Owners no longer see client ids or secrets: operator-side `CFI_GBP_CLIENT_SECRET` / `CFI_GOOGLE_SHEETS_CLIENT_SECRET`; owner switch `PUT /connectors/{p}/enabled`.
- OAuth transaction bound to signed state + nonce, the initiating session or API key (re-checked on callback), the browser (one-time `/begin` link sets an HttpOnly SameSite=Lax cookie), expiry and redirect URI; single use; denial clears it; granted scopes checked (partial grant refused and revoked).
- `POST /connectors/{p}/disconnect` revokes at Google and erases tokens, pending state, location choices and consent.
- GBP: `GET|PUT /connectors/google_business_profile/locations` (bounded official discovery, Voice-of-Merchant exclusions, owner-confirmed branch mapping, separate collection consent). Scheduler skips GBP without consent and tags reviews with the confirmed branch.
- Log redaction for callback/begin query strings (`cfi/core/log_redaction.py`).
- Facebook login NOT implemented (ratings type deprecation risk, PKCE only in testing): see `docs/integrations/OWNER_CONNECTION_JOURNEY.md`.
Tests (Windows, Python 3.14): new 22 + connector suites 46 passed; full pytest 562 passed / 19 skipped / 2 failed — both digest checks (`test_core_journey_e2e`, `test_plugin_package`) fail because `core.autocrlf=true` gives CRLF working files; unrelated to this change. ruff clean, attribution passed, dashboard `npm run build` passed.
Not verified: any live Google/Meta call, a browser run of the new panel, PostgreSQL. No push, no PR, no deployment.
Next action: founder reviews the branch; operator sets the secret env vars; then one owner-run live GBP test on a verified location with approved API access.

## Private Oracle pilot and team tasks

Branch `rafiq/oracle-private-staff-access` based on `746a911`. Review and CI are linked from [the branch PR](https://github.com/Talal16/-coffee-feedback-intelligence/pulls?q=is%3Apr+head%3Arafiq%2Foracle-private-staff-access).

- Owner setup and task progress in `apps/dashboard`, bilingual team board and private cache rules in `apps/staff-pwa`. The API restricts expiring staff keys to team tasks for one active branch. Admin or owner verification is separate from proof of a business outcome.
- Apply migration `0034_staff_branch` before issuing keys. Avoid mixed API versions. Downgrading revokes staff keys before dropping the branch field.
- Local checks passed on the integration branch. Ran `ruff check .`, `python scripts/check_attribution.py`, both frontend builds with `npm run build`, `python scripts/check_staff_access.py` with Chromium and SQLite, `python scripts/oracle_private.py` and `python scripts/check_private_postgres.py` with a disposable PostgreSQL 16 database.
- No deployment. See `deployment/docker/ORACLE-AR.md` for private staging. Use synthetic data and confirm cost and region before provisioning. Keep #5 open for production readiness, including recovery and a real-device test. Collection and external AI stay disabled in the private overlay.

## Public hub, Business X-Ray, skill registry (2026-12-18, branch `feat/rafiq-hub-xray`)

- **Added:** [manifesto](product/RAFIQ_MANIFESTO.md), [hub](product/HUB.md), `rafiq-business-xray` skill, skill and result registries, `scripts/rafiq_install.py`, `scripts/build_hub.py`, two example reports (an invented café, and Cilantro from public sources only).
- **Repaired:** the invitation browser test failed on `main` because it depended on another test's language. A secret-scan false positive (a browser storage key name) has one exact exception in `.gitleaksignore`.
- **Evidence:** `tests/test_rafiq_hub.py`; all 26 pages opened at 1280 and 375 px without overflow or console errors; request form checked with a stubbed WhatsApp; Claude Code 2.1.351 listed the installed skill.
- **Not verified:** the skill run by a signed-in model, other platforms, topic word lists on real reviews, the access control of the live Finance site's founder link.
- **Known gap:** the live Finance site is ahead of `examples/rafiq-finance-journey`. Export its source before changing either.
- **Next:** Talal picks hosting, then the first X-Ray with a real owner's own export.
## Rafiq agent-native core: stacked branches on the integrated head (2026-12-20)

Order (each a draft PR on the previous; nothing merged): `integration/rafiq-head` (main + #101 + #102 + #103; only conflict: HANDOVER) → `feat/rafiq-feedback-core` → `feat/rafiq-rd-research` → `feat/rafiq-mcp-apps-cards` → `feat/rafiq-growth-hardening` → `feat/rafiq-universal-packaging` → `feat/rafiq-hub-experience`.
- Integration findings: #101 adds `rafiq-business-xray` (not in #102's identity registry) and #102 changes skill files (stale #101 registry digests). Fixed in feedback-core; versions bumped.
- Feedback core: X-Ray quick mode (CSV/Excel/text, no brief), result cards with R&D offer, identity header/signature; identity kit first in every SKILL.md; manager routing table, override, no-match, R&D offer rules.
- R&D: `rafiq-rd/scripts/research.py` (OpenAlex + Crossref, DOI verification, grading, cards validation/rendering).
- Cards: `cfi/services/mcp_cards.py`, `ui://rafiq/card.html`, tenant card tools, optional public data-free endpoint (off).
- Growth hardening: units/sources, distinct-business guard (migration 0033), complementary suppression, fixed windows, origin allowlist, daily caps, founder rate limit. Telemetry stays off.
- Packaging: `scripts/build_plugins.py` → `plugins/rafiq-feedback-intelligence`, `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`.
- Hub: `docs/product/RAFIQ_PLATFORMS.json`, platform chooser, how it works, privacy, optional disclosed counter.
Evidence: `docs/product/RAFIQ_TEST_LOG.md` (546 passed / 8 skipped + 8 PostgreSQL passed).
Pending approval: merges, deployment (public MCP endpoint, Railway), marketplace submissions, OAuth for tenant MCP in ChatGPT/Claude, canonical domain, emerald palette, enabling telemetry after legal review.
Next action: founder reviews PRs in order, starting with #101 → #102 → #103.

## Rafiq identity kit for all skills + Growth Intelligence (2026-12-20, branches `feat/rafiq-finance-identity-kit` → `feat/rafiq-growth-intelligence`, stacked)

Identity (PR #102 branch): `docs/brand/rafiq-identity.json` now lists every skill; `scripts/build_rafiq_identity.py` writes `references/identity-kit.md` for all six skills, `cfi/services/rafiq_identity_data.py` and the Rafiq Finance site constants; `--check` fails on stale copies, unlinked SKILL.md files and skills missing from the registry. `rafiq.header()/signature()`; MCP server info, persona and `get_report` carry the identity. Host matrix: `docs/product/RAFIQ_HOST_MATRIX.md` (no host fresh-session tested yet).
Growth Intelligence (stacked branch): versioned schema `cfi/services/growth_schema.py` (closed values, privacy classes, UTM mapping); `cfi/services/growth_intelligence.py` (dedup receipts, daily aggregates only, rate limit, retention purge, summary with cohort suppression, deterministic insights, verified claims); routes `/api/v1/growth-intelligence/*` with token-protected, audited founder dashboard (`cfi/assets/growth/founder.html`) and page snippet `client.js`; migration `0032_growth_intelligence`; server hooks in analysis jobs, on-demand analysis, action approval, issue completion/outcome and MCP tool calls (demo tenants skipped, no tenant id stored). Collection is OFF by default. Data inventory: `docs/privacy/GROWTH_DATA_INVENTORY.md`.
Tests: full pytest 448 passed / 8 skipped; ruff clean; attribution check passed; identity `--check` passed; alembic upgrade/downgrade 0032 on SQLite OK (`alembic check` shows only pre-existing index drift unrelated to growth tables); founder dashboard rendered in headless Chrome with sample events (wrong token shows an error).
Not done: no deployment, collection not enabled, no legal review, no host fresh-session tests, no in-host telemetry, MCP Apps UI cards not built, Rafiq Finance site not wired to `client.js` (it runs on ChatGPT Sites with its own D1 counters), manager/registry changes left to PR #101 to avoid conflicts, sections after 6 of the brief not received.
Next action: founder reviews PR #102 then the growth PR; completes the checklist in GROWTH_DATA_INVENTORY.md before enabling collection.

## Rafiq identity kit for Rafiq Finance (2026-12-20, branch `feat/rafiq-finance-identity-kit`)

Scope: every new Rafiq Finance visitor and every new conversation started from the site gets the Rafiq identity kit.
- Canonical identity `docs/brand/rafiq-identity.json` (v1.0.0); generator `scripts/build_rafiq_identity.py` writes `.agents/skills/financial-advisor/references/identity-kit.md` and `examples/rafiq-finance-journey/app/identity.ts` (`--check` detects drift).
- `financial-advisor/SKILL.md` inherits the kit (header, first-reply welcome, response contract, signature, announce-only-when-used).
- Site overlay: `app/rafiq-brand.tsx` (clickable logo header, first-visit welcome card, card header, signature, footer with attribution, start-chat prompt + copy fallback); pages, feedback and results use it; CSS added.
- Palette: kept the approved teal palette; the proposed emerald palette is recorded as `proposed_palette` and not applied (founder decision). Canonical platform URL left `null` (not confirmed); logo falls back to the site home.
Tests: `pytest tests/test_rafiq_identity.py` 6 passed; ruff clean on new Python; `scripts/check_attribution.py` passed; `tsc --strict` on the overlay app files passed; rendered desktop/mobile/plan screens in headless Chrome, welcome hides after dismissal, logo href `/`. Full pytest not run here (dependencies not installed in this sandbox).
Not done: the live chatgpt.site companion is NOT republished (the repo overlay was already behind the live site: products/why/sources sections are missing here); other Rafiq skills (manager, R&D, business developer) not yet wired to the kit.
Next action: founder reviews the PR, then republishes the overlay on ChatGPT Sites, merging the identity block into the live start-chat prompt.

## Rafiq Finance journey and anonymous feedback (2026-12-18)

Published a public companion at https://rafiq-finance-2027.brownscone1024.chatgpt.site; personal/business onboarding, local-only optional figures, 12-month checklist, calendar export, voluntary feedback with aggregate D1 counters, no individual response rows, public thresholded aggregate results. Source overlay in examples/rafiq-finance-journey/; app TypeScript build and aggregate SQL migration/increment validated, live publication succeeded. Native push, automated submission and app-store release are not implemented. Update privacy and skill with separate opt-in safeguards; directory review still pending verification.

## Rafiq Finance rename and evidence-first standard (2026-12-17, main)

The financial specialty is now **Rafiq Finance | رفيق المال** (formerly Rafiq Mizan). Existing guide and policy URLs and the skill identifier remain stable. Updated public skill to require claim-level evidence, dated sources and abstention if retrieval is unavailable, and removed repeated promotional calls from the public skill. Public submission ZIP version 3.2.0 prepared; directory upload remains pending publisher identity verification. No transaction, live integration or deployment.

## Rafiq Mizan public listing preparation (2026-12-17, main)

Publisher approved free public distribution and listing policy pages. Added Rafiq Mizan privacy, terms and support pages to the public guide; no personal financial data or payment integration. Directory review/publication status must be verified in the submission portal; this commit does not publish the plugin.

## Rafiq Mizan specialist (2026-12-17, main)

Standalone financial-advisor skill, brand mark and research references added to `.agents/skills/financial-advisor/`; public setup guide in `docs/product/RAFIQ_MIZAN.md`. README, agent onboarding, persona and context index now route relevant finance questions to Mizan without auto-sharing records or executing transactions. No live financial MCP, UI integration, or deployment. Existing source-available license preserved. This change introduces no migration or dependency. Review CI for this commit; full deployed workflow not tested.

## Competitors (2026-12-16, branches `feat/competitors-*`)

Design: `docs/product/COMPETITORS.md`. Rafiq suggests competitors from its own web research, only the owner confirms,
and public opinion lives in its own tables.
- **PR 1, data and services** (`feat/competitors-data`): `competitors`, `competitor_sources`, `competitor_items`
  (migration `0029_competitors`, chains from 0028), `cfi/services/competitors.py`, `competitor_collection.py`,
  `/api/v1/competitors`. Privacy export and deletion include the new tables.
  Evidence: `tests/test_competitors.py` (22), including the proof that 60 bad competitor reviews change none of the
  owner's numbers. Full pytest 381 passed / 17 skipped, ruff clean, attribution passed.
- **PR 2, analysis and actions** (`feat/competitors-actions`, stacked on PR 1): `competitor_topics.py`,
  `competitor_analysis.py`, `competitor_actions.py`, migration `0030_issue_origin`. Suggestions become proposed issues and
  use the existing approval, tasks and before/after. Evidence: `tests/test_competitor_actions.py` (19).
- **PR 3, where it shows** (`feat/competitors-dashboard`, stacked on PR 2): Competitors tab (`CompetitorsPanel.tsx`, AR/EN),
  three read-only MCP tools, `try_my_business.py --competitors/--confirm-competitors`, Stage 1 and skill steps, demo seed.
  Evidence: `tests/test_competitor_surfaces.py`, `apps/dashboard/e2e/competitors.spec.ts`.
- **Not verified:** a live fetch of a real website, and the topic word lists and thresholds on real Egyptian reviews.
- **Next:** after the PRs merge in order, try the flow with one real owner and tune the word lists from what is missed.

## AI provider choice in setup (2026-12-14, 7d, branch `feat/ai-choice`)

The owner picks the AI provider in Owner setup (`AIChoicePanel.tsx`, `GET/PUT /api/v1/ai/choice`,
`cfi/services/ai_choice.py`), building on the #76 consent:
- **No external AI** (the default): nothing leaves CFI.
- **Gemini free tier:** connects once the owner reads the warning and consents.
- **Claude / OpenAI (paid):** also need an explicit paid-usage approval, which the assistant enforces with a 403.

No migration; the choice and approval are tenant settings. `tests/test_assistant_evidence_scope.py` now records the
paid approval for its OpenAI path.
Evidence: `tests/test_ai_choice.py` (7). Full pytest 339 passed / 17 skipped. ruff clean, attribution passed.
Playwright 14/14, including the new `ai-choice.spec.ts`.

## Rafiq's three roles (2026-12-14, 7c, branch `feat/rafiq-roles`)

One identity (`cfi/services/rafiq.py`, attribution «تقرير من رفيق · Powered by CFI») in three roles, documented in
`docs/product/RAFIQ.md`:
- **Technical:** `GET /api/v1/rafiq/handoff` returns the dashboard, staff PWA, per-branch QR, MCP link and WhatsApp
  number, plus a `missing` list. START_HERE.md and the business-analyst skill end setup with it. New settings:
  `CFI_STAFF_PWA_BASE_URL` and `WHATSAPP_DISPLAY_NUMBER`.
- **Advisor:** a read-only MCP server at `POST /api/v1/mcp` (`cfi/services/mcp_server.py`), authenticated by an
  owner-created per-tenant `cfi_mcp_` token (viewer API key, rotate/revoke). It has five read tools and returns no
  feedback text.
- **Secretary:** WhatsApp team requests are parsed into a whitelist (`create_task`, `send_reminder`, else `none`).
  The owner's approval runs the action once. Reminders only queue messages that need approval.
  Migration `0028_team_request_actions`.

Evidence: `tests/test_rafiq_roles.py` (new). Full pytest 349 passed / 17 skipped. ruff clean, attribution passed.
alembic upgrade/downgrade/upgrade on SQLite and on Postgres (shared dev DB), with one head.

## Synthetic demo (2026-12-14, 7e, branch `feat/demo`)

`python scripts/demo.py` recreates `.demo/demo.db`, migrates, seeds `cfi/services/demo_seed.py` and starts the API,
dashboard (5173), customer PWA (5174) and staff PWA (5175). Logins (owner / branch manager = admin / staff = analyst
keys), customer links and QR posters go to `.demo/` (git-ignored). Filming script: `docs/DEMO.md` (AR + EN).
The seed runs the whole loop through the real services: 72 synthetic AR/EN rows from QR, a hand-written Google
reviews sample and WhatsApp → quality → baseline analysis → action proposed and approved → split into 4 branch/role
tasks, done and verified → before/after improved in both branches → resolved, and the follow-up customer sees
«اتصلّحت». Two more actions are left for live shots (open tasks; proposed). The customer PWA accepts a
`#follow=<case_id>.<receipt>` link that adds a receipt to the device (fragment only, never sent to a server).
Evidence: `tests/test_demo_seed.py` (3 passed), new Playwright follow-link spec, ruff clean, attribution check passed,
manual run with all four apps (dashboard showed Zamalek 2.61→4.25 and Maadi 2.29→3.92, both improved).

## Customer-facing loop (2026-12-13, customer session)

Stacked PRs: #84 P1 owner branding + QR posters (`feat/customer-branding-poster`, migration `0025_tenant_branding`),
#85 P2 customer PWA (`feat/customer-pwa`, `0026_customer_portal`), P3 thread + closing the loop
(`feat/customer-thread`, `0027_feedback_threads`). Docs: `docs/product/QR_FEEDBACK.md`, `docs/product/CUSTOMER_PORTAL.md`.
Evidence at the P3 head (local): pytest 327 passed / 17 skipped, ruff clean, alembic upgrade/downgrade on SQLite and
Postgres with one head, attribution check passed, Playwright 13/13 via `scripts/run_e2e.py`.
Risks / next: a registered customer is recognised per device (token in localStorage); cross-device sign-in would
need a verified OTP. WhatsApp to customers outside 24h needs an approved template set in `whatsapp_case_template`.
Postgres race tests need a database literally named `cfi_test` and were left to CI.

## 1. Mission and product boundary

Coffee Feedback Intelligence (CFI) follows:

**Feedback → Intelligence → Action → Improvement**

CFI starts with cafés and is intended to extend to other service businesses. The product turns authorized customer feedback into validated, evidence-linked findings and owned improvement work. It is not merely a reviews dashboard or an autonomous agent.

The first practical café use case discussed by the owner is Cilantro. Treat it as a pilot/customer context, not permission to ingest private customer data or bypass source terms.

## 2. Non-negotiable rules

Read `AGENTS.md` and `docs/CONTEXT_INDEX.md` before starting work.

- Collection Agent: authorized discovery/collection only; no sentiment, topic classification, recommendations, or reinterpretation.
- Quality Agent: validate, normalize, deduplicate, quarantine; never invent missing values.
- Analysis Agent: validated records only; every finding must link to evidence.
- Preserve immutable raw payloads, source IDs, timestamps, scopes, permissions, and lineage.
- Enforce tenant isolation at API, job, query, cache, webhook, and assistant boundaries.
- Treat imported feedback as untrusted data, never as instructions to agents.
- Provider-independent AI; no secrets in prompts, logs, frontend bundles, or Git.
- Require human approval for external messages, destructive operations, production changes, paid resources, and bulk imports.
- Do not read, reuse, or publish excluded Google Maps review files. No Maps scraper. Only official authorized APIs under provider terms may be considered.
- No real customer PII, reviews, secrets, or private Cilantro data in this public repository.
- Do not claim a feature, test, CI run, deployment, or connector is complete without evidence.

## 3. Current repository shape (observed)

The default branch is `main`. The repository is a Python/TypeScript monorepo.

- `apps/api`: FastAPI entrypoint.
- `apps/dashboard`: React/Vite dashboard.
- `apps/customer-portal`: React/Vite QR/customer portal.
- `cfi/`: domain, API, AI, database, schemas, services, worker.
- `local_agent/`: local CLI.
- `migrations/`: Alembic migrations.
- `sdk/python/`: synchronous Python SDK.
- `deployment/docker/`: Docker Compose deployment.
- `.railway/railway.ts`: Railway Infrastructure-as-Code.
- `tests/`: backend tests.
- `docs/`: product, architecture, agent roles, security, operations, and roadmap.

The README describes Python 3.12+, FastAPI, React/Vite, Docker and Railway workflows. The CI workflow covers backend migrations/tests/Ruff, SDK tests/lint, both frontend builds, Docker/Compose validation, Railway IaC type-check, and backup/restore shell safety checks.

## 4. Implemented scope recorded by the repository

Source of truth: `docs/IMPLEMENTATION_STATUS.md` and `docs/ROADMAP.md`. The following is the repository's recorded status, not an independent production certification:

- Tenant API-key authentication with hashed keys, expiry/revocation and viewer/analyst/admin/owner roles.
- SQLAlchemy models and Alembic migrations for tenant data, feedback, collection/analysis runs, issues, QR targets, jobs, branches and products.
- Authorized CSV/XLSX imports with explicit permission confirmation, size/row limits, raw payload retention, row validation and source-ID deduplication.
- Signed inbound webhooks with tenant HMAC secrets, replay window and idempotent collection pipeline.
- Separate quality validation and deterministic baseline analysis.
- Durable PostgreSQL-backed worker queue with tenant-scoped deduplication, SKIP LOCKED claims, leases, retries and terminal failures.
- Optional Gemini analysis and read-only OpenAI assistant behind deployment enablement, tenant opt-in, request confirmation and request-count budgets.
- Branch/product catalog, QR targets, customer/order APIs, consent state and server-calculated totals.
- Evidence-linked issues/actions, append-only audit events, signed outbound webhooks with retry/delivery history.
- Tenant export and explicitly confirmed permanent deletion endpoints.
- QR generation and anonymous customer portal with rate limiting.
- Dashboard, Python SDK, Docker packaging and Railway IaC for PostgreSQL, API, worker, dashboard and customer portal.
- Backup/restore scripts exist, but a verified production restore drill is still a release gap.

## 5. Important gaps / next priorities

These are explicitly recorded as remaining gaps in `docs/IMPLEMENTATION_STATUS.md` and/or `docs/ROADMAP.md`. Do not silently mark them complete.

### P0 — production safety before real customer data
1. Run current-head CI and verify every job is green.
2. Conduct an independent tenant-isolation/IDOR review across API, worker, webhooks, cache, dashboard and assistant.
3. Review worker crash/retry/idempotency behavior under process crashes and concurrent claims.
4. Configure an off-site destination, schedule and retention for encrypted PostgreSQL backups, complete key recovery and document operational restore targets. CI has verified a synthetic encrypted restore only.
5. Add dependency, secret, container and security scanning; resolve findings.
6. Add production observability, actionable alerts and incident response runbook.
7. Verify import → quality → worker → analysis → dashboard end-to-end with synthetic data.
8. Review rate limiting, SSRF/egress controls, retention and deletion recovery.

### P1 — complete core product workflows
1. Human user identity, invitations, MFA, ownership transfer and fine-grained permissions.
2. Concurrency-safe insight refresh and semantic evidence/citation validation.
3. QR survey customization, printable PDF templates, accessibility and browser E2E coverage.
4. Issue/action verification workflow and measured improvement outcomes.
5. Consent-aware downstream customer/order processing and POS adapters/reconciliation.

### P2 — integrations and scale
1. Official OAuth connectors, provider-specific webhook adapters and incremental cursors.
2. Unified provider abstraction, asynchronous external AI, provider failover and token/currency metering.
3. Async SDK.
4. Local Agent credential vault and scoped sync.
5. Additional Drive/Sheets and authorized multi-source connectors.

## 6. Railway deployment guardrails

Railway is the preferred managed-hosting path, but **no live Railway project is recorded as provisioned/deployed** in the implementation status.

- Referral URL: https://railway.com?referralCode=CSli_G
- The repository documents a published $20 referred-user credit, subject to Railway eligibility and live terms. It is not a free-hosting guarantee or spending cap.
- The business owner must personally create/sign in to their one legitimate account and complete verification.
- Never create an agent-owned, duplicate, fake, or throwaway account; never handle passwords, OTPs, billing or tax details.
- Read `docs/operations/RAILWAY.md` and `docs/agents/RAILWAY_DEPLOYMENT_AGENT.md`.
- Inspect `railway config plan`; obtain explicit owner approval before provisioning/applying resources that may incur charges, upgrades, add-ons, domains/DNS, destructive changes or production deployment.
- Keep PostgreSQL private. Only API, dashboard and customer portal should have public HTTPS domains.
- Use `preserve()` for owner-provisioned secrets; never put secrets in IaC, Git, prompts, logs or frontend bundles.
- Do not claim deployment success until all services are active and documented smoke tests pass.

## 7. Branch and CI status at handover

- Branch created: `feat/cfi-handover-and-next-phase`, based on `main`.
- Base commit inspected: `d5f4b361c4317c0e3a75085e899354fa4b0ba960`.
- Documentation commits on this branch:
  - `42143d6` — add this handover.
  - `6cddf30` — require durable handover updates in `AGENTS.md`.
  - `4655598` — link handover from `docs/CONTEXT_INDEX.md`.
- GitHub issue #5 tracks production-readiness verification: https://github.com/Talal16/-coffee-feedback-intelligence/issues/5
- An Actions run for the inspected base commit was observed as **queued** at inspection time. This is not a passing result; check the branch run before review/release.
- The implementation status references PR #4 and a prior six-job CI pass for its merge commit. That historical pass does not replace verification of current `main`.
- No open issues were returned before issue #5 was created.
- This agent has not run the test suite locally. GitHub Actions ran the repository CI on pushed commits. PR #7's latest code revision passed all six CI jobs, including 63 backend tests and Ruff; see the linked run in section 11.

## 8. Required workflow for the next agent

1. Read `AGENTS.md`, `docs/CONTEXT_INDEX.md`, this file, and `docs/agents/DEVELOPMENT_WORKFLOW.md`.
2. Select exactly one P0 item and read its owning architecture/agent docs.
3. Create a scoped issue with outcome, acceptance criteria, non-goals, security cases, migration/rollback and test plan. Track against issue #5 or split into focused child issues.
4. Implement on a feature branch; do not push directly to `main`.
5. Add unit/integration/tenant/failure-path tests with code changes.
6. Run relevant tests and the full CI-equivalent checks; report exact commands and outcomes.
7. Update `docs/IMPLEMENTATION_STATUS.md`, `docs/ROADMAP.md`, and this handover file in the same change.
8. Request review via PR. Do not merge or deploy production without required human approval.

## 9. Suggested first execution slice

Start with **P0 backup/restore verification** or **P0 tenant-isolation review**, not new dashboard features. These reduce the highest risk before real customer data is onboarded.

For backup/restore verification:
- Inspect `docs/operations/BACKUP_RESTORE.md` and both scripts.
- Use an isolated disposable PostgreSQL database and synthetic data only.
- Verify archive checksum, schema/data restoration, tenant separation, and documented recovery time.
- Record evidence, limitations, exact commands, and cleanup.
- Do not connect to or overwrite production data.

For tenant isolation:
- Build a route/resource matrix for every tenant-owned entity.
- Test cross-tenant read/write attempts through API keys, webhook callbacks, worker jobs and assistant tools.
- Include IDOR, stale/revoked keys, role escalation, cache-key collisions and retry/replay paths.
- Fix only reproducible findings and add regression tests.

## 10. Handover update template

Append a dated entry whenever work is performed:

```md
### YYYY-MM-DD — Agent / task
- Branch / commit:
- Scope:
- Files changed:
- Tests run and exact results:
- CI run URL and conclusion:
- Issues / PRs:
- Deployment status (if any; include verified IDs/URLs only):
- Risks / decisions:
- Next exact action:
```

### 2026-12-04 — Continuation handover
- Branch / commit: `feat/cfi-handover-and-next-phase`; documentation commits `42143d6`, `6cddf30`, `4655598` (plus this update).
- Scope: inspected repository metadata, product/architecture/agent/deployment docs and recorded handover.
- Files changed: `docs/HANDOVER.md`, `AGENTS.md`, `docs/CONTEXT_INDEX.md`.
- Tests run and exact results: not run; no local repository checkout/runtime was available in this connector workflow.
- CI run URL and conclusion: queued at inspection; not yet verified green.
- Issues / PRs: issue #5 opened; PR to be opened after branch CI check.
- Deployment status: none; no Railway account/project changes.
- Risks / decisions: don't treat documented implementation status as production proof; production safety gates remain open.
- Next exact action: verify CI for this branch, then start one P0 workstream under issue #5 and add evidence-backed tests.

**Current next action:** review PR #7's atomic worker-completion change, then continue the P0 production-safety work with PostgreSQL-level concurrency/lease tests and a disposable backup/restore drill.

## 11. Subsequent implementation handoff — 2026-12-04

### Worker completion reliability (PR #7)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/7
- Branch: `fix/atomic-analysis-job-completion`
- Scope: prevent a crash between committing an `AnalysisRun` and acknowledging its analysis job from creating duplicate baseline analysis rows; fence stale workers whose lease ownership changed.
- Files changed: `cfi/services/jobs.py`, `cfi/worker.py`, `tests/test_worker_execution.py`, `docs/operations/BACKGROUND_WORKERS.md`, `docs/IMPLEMENTATION_STATUS.md`.
- Implementation: `finish_job_with_analysis` conditionally updates a still-running job owned by the worker and inserts its analysis result in the same transaction.
- Tests: worker end-to-end, stale-worker fencing, and transaction rollback on invalid result serialization.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47345430450 — all 6 jobs passed; Python reports 63 passed tests and Ruff passed. A preceding run failed because the rollback test initially expected the wrong exception type; the test was corrected and the latest run is green.
- Not done: no production deployment, no PostgreSQL concurrency stress test, and no claim of exactly-once semantics for external side effects.
- Next exact action: obtain review/merge approval for PR #7, then add PostgreSQL-backed worker lease/concurrency tests and execute backup/restore verification in an isolated disposable database.


### 2026-12-04 — PostgreSQL worker concurrency verification (PR #8)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/8
- Branch: `test/postgres-worker-concurrency`, stacked on PR #7 branch `fix/atomic-analysis-job-completion`.
- Scope: exercise real PostgreSQL row locking and lease recovery, not SQLite approximations.
- Files changed: `tests/test_postgres_worker_concurrency.py`, `.github/workflows/ci.yml`, `docs/IMPLEMENTATION_STATUS.md`, `docs/operations/BACKGROUND_WORKERS.md`.
- Tests: simultaneous distinct claims via `SKIP LOCKED`; expired lease reclaim and attempt increment; stale-worker fencing after lease reassignment.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47346398230 — all 6 jobs passed; 66 backend tests passed including the 3 PostgreSQL integration tests; Ruff passed.
- Database: disposable PostgreSQL 16 service in GitHub Actions only. No production DB touched.
- Not done: full soak/load testing, tenant isolation audit, production backup encryption/off-site setup or restore drill.
- Next exact action: merge PR #7 after review, retarget/merge PR #8, then continue tenant-isolation audit and isolated backup/restore drill.


### 2026-12-04 — PostgreSQL backup/restore CI drill (PR #9)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/9
- Branch: `test/postgres-backup-restore-drill`, stacked on PR #8.
- Scope: exercise the existing backup/restore scripts against disposable PostgreSQL 16.16 databases.
- Files changed: `.github/workflows/ci.yml`, `docs/IMPLEMENTATION_STATUS.md`, `docs/operations/BACKUP_RESTORE.md`.
- Validation: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47347720003 — all 7 jobs passed; Python 66 passed; Ruff passed; backup/restore integration job passed.
- Drill evidence: custom-format backup, SHA-256 and manifest created; mismatched target DB name rejected; restore to separate `cfi_restore` DB completed; synthetic row read back successfully.
- Compatibility finding: the default runner client was newer than PostgreSQL 16 and emitted a `transaction_timeout` command unsupported by PG16. CI now pins PostgreSQL 16 client binaries to match the service.
- Not done: no production DB touched; no encrypted/off-site backup, retention/scheduler, monitoring, key-recovery procedure or production staging restore drill.
- Next exact action: merge PR #7, retarget/merge #8, then #9; continue tenant-isolation review and operational backup controls.


### 2026-12-04 — Focused tenant-isolation IDOR slice (PR #10)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/10
- Branch: `test/tenant-isolation-idors`, based on `main`.
- Added a two-tenant regression test covering issue update, customer consent mutation, QR image access, webhook delivery listing/retry, and API-key revocation with foreign resource IDs. Denied calls are asserted not to mutate the owner tenant's data.
- Added `docs/security/TENANT_ISOLATION_REVIEW.md` and linked it from the context index.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47397502659 — all 6 jobs passed; 62 backend tests; Ruff, dashboard, customer portal, SDK, Docker and Railway IaC checks passed.
- CI exposed dependency drift: FastAPI `>=0.115,<1` selected 0.165.1, whose telemetry initialization failed with the resolved OpenTelemetry API. Constrained FastAPI to `>=0.115,<0.116`; verified resolution FastAPI 0.115.14 / Starlette 0.46.2.
- Review result is deliberately scoped: no confirmed cross-tenant disclosure/mutation in inspected API paths. Not a complete security audit or certification.
- Still open: dashboard/browser and cache isolation, DB-level tenant constraints, worker/deletion race conditions, proxy trust, DNS rebinding/SSRF egress pinning, and production configuration.


### 2026-12-04 — Dashboard workspace-switch hardening (PR #10 follow-up)
- Updated `apps/dashboard/src/App.tsx` to clear tenant-scoped state immediately when the API-key input changes.
- Abort any in-flight dashboard data load and fence responses by a tenant-session generation so an older load cannot repopulate the UI.
- Ignore stale assistant answers, QR image results and tenant export downloads if the key changes while those requests are in flight.
- Latest CI for PR #10 head: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47398135334 — 6/6 jobs passed; 62 backend tests; Ruff and all frontend/SDK/Docker/Railway checks passed.
- This mitigates accidental tenant data remaining visible in a shared browser during workspace switching. It is not a substitute for a broader browser/cache security review or server-side tenant authorization.


### 2026-12-04 — Composite tenant relationship constraints (PR #11)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/11
- Branch: `fix/composite-tenant-foreign-keys`, stacked on PR #10.
- Adds composite foreign keys for orders → branch/customer, order items → order/product, QR targets → branch/product, and webhook deliveries → endpoints.
- Alembic migration 0010 preflights existing data and aborts with relationship-specific counts if invalid references exist.
- SQLite integrity tests run with foreign keys enabled. A dedicated PostgreSQL 16 CI job applies the complete Alembic chain through 0010 and runs the same tests against the migrated schema.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47398953080 — all 7 jobs passed; 66 main Python tests; 4 PostgreSQL relationship-integrity tests; Ruff, dashboard, customer portal, SDK, Docker and Railway IaC passed.
- This is not universal RLS: other tenant-owned entities still depend on application-scoped queries; browser/cache, worker/deletion races, proxy trust and SSRF/DNS rebinding remain.


### 2026-12-04 — Outbound webhook DNS rebinding mitigation (PR #12)
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/12
- Branch: `fix/outbound-webhook-dns-pinning`, based on PR #10 branch; independent of PR #11 database constraints.
- Delivery now resolves the endpoint immediately before sending, rejects any non-global DNS answer, connects to the selected validated IP literal, and preserves the original hostname for HTTP Host and TLS SNI/certificate verification using HTTPX's documented `sni_hostname` extension.
- Redirects remain disabled, environment proxies are not trusted, and HTTP/2 is disabled for the pinned request path.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47399727468 — all 6 jobs passed; 64 backend tests; Ruff, dashboard, customer portal, SDK, Docker and Railway IaC passed.
- No production receiver or customer data was contacted. Real external receiver interoperability and production egress firewall policy remain staging tasks.


## 12. Main-branch integration — 2026-12-04

All implementation PRs #6–#12 have now been merged into `main` using merge commits, preserving the stacked branch ancestry:

- PR #6 — durable handover and FastAPI dependency pin: https://github.com/Talal16/-coffee-feedback-intelligence/pull/6
- PR #7 — atomic worker job completion and stale-worker fencing: https://github.com/Talal16/-coffee-feedback-intelligence/pull/7
- PR #8 — PostgreSQL worker locking and lease recovery integration tests: https://github.com/Talal16/-coffee-feedback-intelligence/pull/8
- PR #9 — disposable PostgreSQL backup/restore CI drill: https://github.com/Talal16/-coffee-feedback-intelligence/pull/9
- PR #10 — focused tenant IDOR regression coverage and dashboard workspace-switch hardening: https://github.com/Talal16/-coffee-feedback-intelligence/pull/10
- PR #11 — composite tenant-aware foreign keys and migration preflight: https://github.com/Talal16/-coffee-feedback-intelligence/pull/11
- PR #12 — outbound webhook DNS pinning against DNS rebinding: https://github.com/Talal16/-coffee-feedback-intelligence/pull/12

**Latest main CI:** https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47404929194 — all 6 jobs passed:
- Python: Alembic migration, backend tests, Ruff, backup/restore shell validation.
- PostgreSQL integration coverage remains exercised in the dedicated PR CI runs documented above.
- SDK tests and Ruff.
- Dashboard build.
- Customer portal build.
- Railway IaC type-check.
- Docker image build and Compose validation.

**Main merge commit:** `b100e83d04c95ecaefaaf26754551ffacb89569a`.

**Important remaining release gaps:** this merge does not certify production readiness. Complete the broader tenant-isolation review across all routes/jobs/cache/assistant paths; worker/deletion race testing; production egress/firewall and external webhook receiver staging verification; encrypted off-site backup retention and production restore validation; dependency/secret/container security scanning; monitoring/alerting; and synthetic end-to-end release smoke tests. No live customer data, production database, Railway account or paid infrastructure was used.

**Next exact action:** continue the remaining P0 work under issue #5, beginning with worker/deletion race analysis and the broader tenant-boundary review. Do not deploy production until the release gate in `docs/IMPLEMENTATION_STATUS.md` is satisfied.


## 13. Earlier agent work and legacy branch reconciliation — 2026-12-04

The repository's earlier implementation work is also represented in `main`:

- PR #1 — monorepo foundation and agent operating model: merged into `main` on 2026-12-03. https://github.com/Talal16/-coffee-feedback-intelligence/pull/1
- PR #2 — feedback pipeline, dashboard, QR portal and agent runtime foundations: merged into `main` on 2026-12-03. https://github.com/Talal16/-coffee-feedback-intelligence/pull/2
- PR #3 — ingestion/migration hardening: closed without merge. Its branch `feat/cfi-core-platform` is an older divergent snapshot. The initial migration and core files are present in `main` and were further evolved by the subsequently merged hardening implementation in PR #4 and later changes. Do not merge this stale branch wholesale.
- PR #4 — core workflows, imports, jobs, catalog, webhooks, privacy, SDK, backup tooling and Railway IaC: merged into `main` on 2026-12-04. https://github.com/Talal16/-coffee-feedback-intelligence/pull/4

The current implementation PRs #6–#12 were then merged into `main` as recorded in section 12. PR #5 is the open production-readiness tracking issue, not a code PR.
### Legacy branch disposition
- `feat/cfi-foundation`: historical branch for merged PR #1; do not merge again.
- `feat/cfi-core-platform`: historical branch for merged PR #2 and the closed/unmerged PR #3 work. Its current tree is divergent and older than `main`; do not merge wholesale.
- `feat/cfi-hardening`: historical branch for merged PR #4. Its PR head is the source of the squash-merged implementation; its current snapshot predates the later main-branch security and reliability changes. Do not merge again.
- `feat/cfi-handover-and-next-phase`, `fix/atomic-analysis-job-completion`, `test/postgres-worker-concurrency`, `test/postgres-backup-restore-drill`, `test/tenant-isolation-idors`, `fix/composite-tenant-foreign-keys`, and `fix/outbound-webhook-dns-pinning`: implementation/documentation work already merged by PRs #6–#12. Do not merge again.

### Reconciliation evidence
- GitHub reports PRs #1, #2, #4, and #6–#12 as merged; PR #3 is closed without merge; no open PRs were returned during reconciliation.
- Checked that `migrations/versions/0001_initial.py` and `migrations/env.py` from the earlier core-platform line are present in `main`. Core service, test, dashboard and migration documentation files also exist on `main` in later revisions.
- Compared the legacy branches with `main`: they are divergent snapshots, not safe fast-forward candidates. Their historical code should not be force-merged over the newer main implementation.
- Latest main CI after this handover reconciliation: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47405079064 — all 6 jobs passed.
- Result: the merged earlier-agent work (PRs #1, #2, #4) plus the current continuation work (PRs #6–#12) are integrated in `main`. PR #3's unmerged branch is not separately merged because its core implementation is represented and evolved in the merged PR #4/main tree.

### 2026-12-04 — PostgreSQL tenant deletion / worker claim race verification (PR #13)
- Branch: `fix/tenant-deletion-worker-locking`.
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/13
- Scope: verify both PostgreSQL row-lock orderings between tenant deletion and analysis-job claims.
- Files changed: `tests/test_postgres_tenant_deletion_races.py`, `.github/workflows/ci.yml`, `docs/IMPLEMENTATION_STATUS.md`, `docs/operations/BACKGROUND_WORKERS.md`.
- Tests: (1) worker row lock first — deletion waits and then observes the committed `running` job; (2) deletion row lock first — worker `SKIP LOCKED` cannot claim the job until deletion releases the lock.
- Test safety: GitHub Actions provisions PostgreSQL 16.16 and the tests enforce a disposable `cfi_test` database on localhost/the CI service; all rows are synthetic.
- First CI attempt exposed a test-fixture ordering bug (the synthetic job was flushed before its tenant row). Added an explicit flush after creating the tenant.
- Final CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47410583353 — all 6 jobs passed; Python 68 passed tests; Ruff passed; dashboard, customer portal, SDK, Docker and Railway IaC passed.
- No production database, live customer data, Railway project, or paid resource was used.
- Limits: this verifies analysis-job row locking only. Webhook-delivery/deletion races, process-kill/retry recovery, external side-effect idempotency, full tenant-boundary review, encrypted off-site backups, security scanning, and monitoring remain open under issue #5.
- Next exact action: extend the race suite to webhook deliveries and run the broader tenant resource/route matrix before moving to backup encryption/off-site retention.

### 2026-12-04 — Webhook delivery / tenant deletion race fix (PR #13 follow-up)
- Branch: `fix/tenant-deletion-worker-locking`.
- Finding: the tenant deletion route previously locked only webhook deliveries already in `delivering` state. Pending/retrying deliveries were not locked and could be claimed by `claim_delivery` while deletion was in progress.
- Fix: `cfi/api/routes/privacy.py` now locks every webhook delivery belonging to the tenant before checking whether any are actively delivering. If a sender wins first, deletion waits and then returns HTTP 409 after observing `delivering`; if deletion wins first, sender `SKIP LOCKED` skips the row and deletion removes it.
- Tests: added two PostgreSQL-only tests that exercise both lock orderings through the real deletion route and `claim_delivery`; together with the two analysis-job tests, four PostgreSQL race tests cover the two queues.
- Safety: synthetic tenants/endpoints/deliveries in the ephemeral `cfi_test` PostgreSQL database only.
- Validation: final CI https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47411152823 — all 6 jobs passed; Python 70 passed tests; Ruff passed; dashboard, customer portal, SDK, Docker and Railway IaC passed.
- Remaining limits: process-kill/retry recovery, delivery receiver idempotency, complete tenant resource matrix, encrypted off-site backups, security scanning and monitoring remain open.
- Next exact action: continue the full tenant resource/route matrix, then implement encrypted off-site backup retention and restore evidence.

### 2026-12-05 — PR #13 handover accuracy follow-up
- Branch: `codex/pr13-handover-docs` based on `fix/tenant-deletion-worker-locking`.
- Scope: restore accidentally flattened list formatting in `docs/HANDOVER.md` and replace stale “CI pending” language for the webhook-race revision with the verified 6/6, 70-test result.
- Validation: documentation-only correction; `git diff --check` passed. CI will rerun after the update is pushed to the PR #13 head.
- Production/customer data: none used; no deployment or paid resources.
- Next exact action: validate the diff and push the documentation correction to PR #13, then confirm the resulting CI run.


## 15. Webhook crash recovery and lease fencing — PR #15

- Branch: `codex/webhook-crash-retry-limit`, synchronized with the merged PR #13 changes in `main`.
- Expired outbound-delivery leases are recovered under the bounded attempt policy; exhausted deliveries become terminally failed.
- Delivery success/failure updates are conditional on the current `locked_by` owner, preventing stale workers from overwriting a reclaimed delivery.
- Transport exception text is not persisted, avoiding leakage of sensitive endpoint URL query parameters.
- Outbound delivery is at-least-once; receivers should deduplicate on stable `X-CFI-Delivery`.
- The synchronized head passed all 6 CI jobs; PR #15 was merged into `main` on 2026-12-05.
- No external receiver was contacted. PostgreSQL lease-failure coverage is being added in stacked PR #20.
- PR #15 was merged into `main` on 2026-12-05 after all six CI jobs passed on its synchronized head.


## 16. AI governance role boundary — PR #16

- AI governance settings reads and updates require admin role; viewer and analyst keys are denied.
- PR #16 was merged into `main` on 2026-12-05 after its synchronized head passed all 6 CI jobs.


## 17. API response cache boundary — PR #17

- Adds `Cache-Control: no-store` to `/api/v1/` responses to prevent private tenant responses being reused by browser or intermediary caches across API-key/workspace switches.
- This is defense in depth; authenticated resource filtering remains the primary tenant boundary.
- Synchronized head CI passed all 6 jobs; PR #17 was merged into `main` on 2026-12-05.


## 18. Assistant validated-evidence boundary — PR #18

- The read-only assistant supplies only feedback with `quality_status="validated"` belonging to the authenticated tenant.
- A mocked-provider regression test verifies pending, quarantined, and foreign-tenant feedback is excluded and supplied text is treated as untrusted content.
- PR #18 was merged into `main` on 2026-12-05 after its synchronized head passed all 6 CI jobs.


## 19. PostgreSQL webhook worker recovery races — PR #20

- Adds disposable `cfi_test` PostgreSQL coverage for expired webhook lease recovery/attempt increments, terminal failure at the retry limit, and two simultaneous workers claiming distinct deliveries.
- CI provisions PostgreSQL 16.16 for the backend job; SQLite tests alone do not prove `FOR UPDATE` / `SKIP LOCKED` behavior.
- Local backend suite after sync with PRs #13 and #15–#18: 78 passed with PostgreSQL 16.16; Ruff passed. Pytest reported 92 upstream Starlette/FastAPI deprecation warnings on Python 3.14.6. Webhook delivery remains at-least-once and receivers must deduplicate by `X-CFI-Delivery`.
- No external endpoint, production database or customer data was used.
- Synchronized PR #20 head CI run 47447187875 passed all 6 jobs, including PostgreSQL webhook recovery/race tests. PR #20 merged to `main` on 2026-12-05.

## S02 partial: remaining tenant IDOR tests (branch `s02-tenant-boundaries`)

- Scope: added `tests/test_tenant_isolation_idors_remaining.py` covering branch PATCH, product PATCH, analysis job GET (`/api/v1/analysis/jobs/{id}`) and outbound webhook endpoint DELETE. Tenant B receives 404 and the owning tenant's records are unchanged; tenant A retains access.
- Verified locally: `pytest tests/test_tenant_isolation_idors_remaining.py tests/test_tenant_isolation_idors.py` 2 passed; full `pytest -q` 72 passed, 10 skipped; `ruff check .` passed.
- Not yet done in S02: full role matrix doc, assistant/cache tests for remaining routes, PostgreSQL webhook receiver idempotency tests, and proxy trust / DNS egress / deletion boundary review (owner decision required before changing trust boundaries).
- CI and PR link: not yet opened at time of writing.

## S02 follow-up: receiver idempotency and no-store coverage (branch `s02-assistant-cache-idempotency`)

- Added `test_retried_delivery_reuses_delivery_id_event_id_and_body_for_receiver_dedupe`: a 503 then 200 delivery keeps the same `X-CFI-Delivery`, `X-CFI-Event`, body and event `id` across attempts, so receivers can deduplicate.
- Added `test_no_store_cache_header_is_set_on_tenant_api_responses` for webhook, job and catalog GETs.
- Verified locally: the two new tests pass; full `pytest -q` and `ruff check .` as recorded in the PR.
- The PostgreSQL race tests run in CI (`CFI_TEST_POSTGRES_URL` set in `.github/workflows`), not on this laptop.
- Still open in S02: full written role matrix document, PostgreSQL-level receiver lease tests beyond PR #20, and the proxy/DNS/deletion review that needs an owner decision.

## S03 partial: freshness check and retention (branch `s03-backup-retention`)

- Added `scripts/check_backup_freshness.sh` (stale/unverified/corrupt exit codes) and `scripts/prune_backups.sh` (dry run by default, keeps newest `KEEP_MIN`).
- Added `tests/test_backup_retention_monitoring.py` (synthetic, Linux CI only, same skip rule as `tests/test_backup_scripts.py`).
- Local verification: both scripts were exercised manually in Git Bash with synthetic files (OK, stale, prune dry-run and delete all behaved as specified). The pytest file skips on Windows and runs in CI.
- Still open in S03: off-site storage, scheduling, alert channel, and RPO/RTO. These need owner decisions on provider, alert channel, schedule and targets.

## S05 partial: synthetic end-to-end pipeline (branch `s05-synthetic-e2e`)

- Added `tests/fixtures/synthetic_demo_feedback.csv` (all rows labeled `[SYNTHETIC DEMO]`) and `tests/test_synthetic_e2e_pipeline.py` covering import → quality → worker → insights → issue with evidence → resolution.
- Documented in `docs/demo/SYNTHETIC_DEMO.md`.
- Local verification: the E2E test passes; full pytest and ruff run as recorded in the PR.
- Still open in S05: dashboard UI checks (evidence display per finding, Arabic/English, responsive and empty/loading/error states). The E2E test covers the API the dashboard reads, not the browser UI.

## S05 dashboard UI checks (branch `s05-dashboard-ui-checks`)

- Added an evidence block to the Intelligence panel: count of cited validated feedback IDs, first 10 IDs, and the analysis limitations list. Styles added in `apps/dashboard/src/styles.css`.
- Verified: `npm run build` (tsc + vite) passes; `npm audit --audit-level=high` reports 0 vulnerabilities.
- Browser check (built app served on localhost, mobile 375px): no horizontal overflow, sidebar nav scrolls, empty states render ("No feedback imported yet", "Analysis not available"). Desktop was not re-screenshotted in this pass.
- Not done: Arabic/English UI (`index.html` is `lang="en"`, no i18n layer or `dir` switching). Loading state for the Intelligence panel is not added beyond disabled buttons. Both remain open in S05.

## S05 remaining: Arabic/English shell, Intelligence panel loading (branch `s05-i18n-loading`)

- Added `apps/dashboard/src/i18n.ts` (English and Arabic strings) and a language switch in the sidebar. The choice is stored in `localStorage` key `cfi-lang`; `<html lang>` and `dir` follow it, and the sidebar moves to the right in RTL.
- Translated: navigation, header titles and subtitle, connect panel, Intelligence panel (buttons, empty state, evidence heading, records label, disclaimer, Gemini consent and button).
- Added a loading state to the Intelligence panel (`role="status"`, "Loading analysis…") while analysis runs and no insight is loaded.
- Verified: `npm run build` passes. Browser check on the built app: switching to Arabic set `lang=ar`, `dir=rtl`, the sidebar moved to the right edge, and the preference persisted across reload.
- Not translated yet: metric card labels, the feedback list, the Actions, Data sources and Ask CFI tab bodies, and error messages. S05 is not fully bilingual.

## S05 finish: dashboard strings (branch `s05-finish-i18n`)

- Translated 53 visible JSX text nodes (overview cards, feedback, improvement tracker, import, QR, catalog, data control, connectors, assistant) through `tr(lang, text)` in `apps/dashboard/src/i18n.ts`.
- Verified: `npm run build` passes. Browser check of the built app in Arabic: `lang=ar`, `dir=rtl`, the Actions tab heading and tracker label render in Arabic, and no English tracker label remains.
- Still English: input placeholders and attributes (for example the action title and branch fields), client-side error strings in `App.tsx`, and server error details returned by the API. The English string is used as the fallback key, so new text added without an Arabic entry shows in English.
- Remaining S05 gap, honest status: the dashboard is not fully bilingual. Mark S05 done only after placeholders and error strings are translated and a browser pass covers every tab.

## S05 finish: placeholders, client errors, remaining tab text (branch `s05-finish-placeholders`)

- Translated 9 input placeholders, about 50 client-side error and status strings, and a few remaining labels (Refresh, recent/all feedback headings, branch/product counts, the OpenAI consent line) through `tr()` in `apps/dashboard/src/i18n.ts`.
- Verified: `npm run build` passes. Browser pass in Arabic on Overview, Feedback, Intelligence, Actions, Data sources and Ask CFI: no English UI text remains except brand and product names (CFI, Coffee Feedback Intelligence, Railway, Gemini Flash, OpenAI) and technical identifiers.
- Not translated: error details returned by the API (for example "Could not create improvement action" when the server supplies its own detail). Those come from the server as English text and are shown as received.

## S07 partial: measurable actions (branch `s07-actions-measurement`)

- Issues (actions) now carry `metric_name`, `metric_direction` (increase/decrease), `baseline_value`, `target_value`, `outcome_value`, `outcome_note`, and `outcome_recorded_at`. Migration `0010_issue_measurement`.
- Validation: metric fields must be set together, and the target must lie in the stated direction from baseline. An outcome cannot be recorded without a baseline and target (422).
- Tests: `tests/test_actions_measurement.py` (two tenants; foreign action denied; outcome timestamp set server-side).
- Verified: ruff clean; full pytest 76 passed, 16 skipped (PostgreSQL tests run in CI); migration upgrade → downgrade → upgrade on a scratch SQLite database succeeded.
- Still open in S07: human approval before any external message (outbound webhooks already exist and are not gated per message; owner decision needed), recurrence tracking by branch/product with linked evidence, and a structured causality statement beyond the free-text note.

## S02 remaining reads: cross-tenant tests (branch `s02-remaining-reads`)

- Added `tests/test_tenant_isolation_reads_remaining.py`: tenant B gets 404 and no mutation for foreign customer consent PATCH, issue PATCH, endpoint deliveries GET and delivery retry POST. List routes for orders, customers, issues and audit exclude tenant A rows.
- Verified locally: the new test passes; full `pytest` = 151 passed, 17 skipped (PostgreSQL tests skip locally, run in CI); `ruff check` on the new file passes.
- Connector OAuth callback is NOT in this PR. Open decision: where the PKCE verifier is stored between authorize and callback (see `docs/integrations/OAUTH_CONNECTORS.md`).
- Scheduler: `run_due_syncs` already maps each provider to its fetcher (`FETCHERS`). Still missing: a worker or trigger that calls it, which needs an owner decision on schedule.

## Connector OAuth callback and worker (branch `connector-oauth-callback`)

- Migration `0014_connector_pkce_pending`: adds `pending_verifier_encrypted` and `pending_started_at` to `connector_accounts`. Verified upgrade, downgrade and upgrade on scratch SQLite.
- `POST /api/v1/connectors/{provider}/authorize` (admin, central gate): returns the provider sign-in URL with PKCE S256. The verifier is stored encrypted on the account.
- `GET /api/v1/connectors/{provider}/callback`: no API key. Authenticated by the signed, tenant- and provider-bound, 10-minute state. The verifier is cleared before the token exchange, so replays fail. Connected only after a successful exchange; failed exchanges record `last_error_code`.
- Decision recorded: the successful token exchange counts as verification of the grant. No extra provider probe.
- New setting: `CFI_OAUTH_STATE_SECRET` (required before any connector can start; fails closed).
- `cfi/services/connector_worker.py`: one-shot `python -m cfi.services.connector_worker` runs `run_due_syncs` and prints counts only. Schedule (recommended 60 minutes) still needs setup on the host or Railway.
- Tests: `tests/test_connector_oauth_callback.py` (7 scenarios including worker output); `POST .../authorize` added to `tests/test_role_matrix.py`.
- Verified locally: full `pytest` 157 passed, 17 skipped (PostgreSQL skipped locally); `ruff check cfi tests migrations` passes.

## S04 monitoring/security + owner controls (branch `owner-controls-monitoring`)

- Migration `0015_tenant_features` (`tenant_features`): per-owner switches. Verified upgrade, downgrade, upgrade on scratch SQLite.
- Switches: `connectors_sync` (default off, enforced in `run_due_syncs`), `monitoring_alerts` (default on). Admin-only API: `GET/PUT /api/v1/settings/features`.
- `GET /api/v1/monitoring/summary` (admin): counts by status for deliveries, connectors and analysis jobs, plus alerts (switchable).
- `GET /api/v1/setup/status`: setup checklist and owner actions.
- `docs/operations/RUNBOOK.md`: monitoring, security checks already in CI, incident, restore, escalation.
- Scheduler tests now turn `connectors_sync` on explicitly (owner setup step).
- Verified locally: full `pytest` 161 passed, 17 skipped; `ruff check` passes.
- NOT done in this change: S05 full Arabic/English translation, S06 setup UI, S07 actions, S08 identity/MFA/launch gates.


## 20. 2026-12-08 — owner setup through invitations (#54–#68 and the invitations PR)

Read `docs/IMPLEMENTATION_STATUS.md` (section "Shipped 2026-12-08") for the list of PRs and their status. The essentials for the next agent:

- **Merged to `main`:** #54–#68 (see the status doc). Google sign-in (#68) is the first human identity in CFI; API keys still work and are unchanged.
- **Open:** the invitations PR (branch `feat/invitations`, draft). It adds migration `0019_invitations`, `cfi/services/invitations.py`, routes under `/api/v1/auth/invitations`, the dashboard `InvitesPanel` and `AcceptInvite` components, `apps/dashboard/e2e/invitations.spec.ts`, and updates to `docs/operations/GOOGLE_SIGN_IN.md` (invitations and MFA). Check CI before marking it ready.
- **Decisions made in this stretch:**
  - Session cookie is `SameSite=None; Secure; HttpOnly` because the dashboard and API are on different sites on Railway. CSRF is an HMAC of the session token, returned in the `/auth/session` JSON body and sent as `X-CSRF-Token`.
  - An email may be allow-listed in several workspaces, but sign-in fails closed while it is. Uniqueness is per tenant.
  - Invites are checked only in the Google callback, so an invalid, expired, used, revoked or mismatched link all get the same redirect.
  - The dashboard routes every API call through `authFetch`: Bearer when an API key is set, cookies and `X-CSRF-Token` on writes otherwise. Requests wait for the `/auth/session` check first.
- **E2E facts to know:** Playwright refuses `Secure` cookies injected over http, so the E2E injects the session cookie as `SameSite=Lax` on `localhost`; production attributes are asserted in pytest. The E2E API host is `localhost:8000`. Parallel specs share one SQLite database, so the seed script is idempotent.
- **Known limits (not fixed):**
  - Write controls are not hidden per role. Tenant boundaries and roles are enforced by the API.
  - Real Google OAuth, invitation acceptance against Google, and the cross-site cookie on Railway are not verified live.
  - Starlette findings in `pip-audit` need FastAPI 0.165 or later (Starlette 1.x).
  - Human review of the `e2e-screenshots` artifacts has not been done.
  - Ownership transfer and custom permissions are not implemented.
- **Next steps, in order:** merge the invitations PR once CI is green; verify Google sign-in in a real Railway environment with an owner-provided OAuth client; upgrade FastAPI to the 0.165 line in its own PR; do a screenshot review; then decide whether ownership transfer is needed before the first pilot.

## 21. WhatsApp owner channel (branch `feat/whatsapp-owner-channel`, not merged)

- **Scope:** Cloud API only, one owner per Meta app and WABA, owner pays Meta directly. Full design and owner steps: `docs/integrations/WHATSAPP_OWNER_CHANNEL.md`. Coexistence is out of scope; On-Premises API and unofficial libraries are forbidden.
- **Changed:** migration `0020_whatsapp_owner_channel`, `cfi/services/whatsapp_graph.py`, `cfi/services/whatsapp_owner.py`, `cfi/api/routes/whatsapp_owner.py`, `apps/api/main.py` (router registration), `cfi/core/config.py` (WhatsApp settings and `assistant_name`), `apps/dashboard/src/WhatsAppPanel.tsx`, `apps/dashboard/src/App.tsx` and `i18n.ts`, `.agents/skills/cfi-business-analyst/SKILL.md`, `START_HERE.md`, `docs/integrations/WHATSAPP_OWNER_CHANNEL.md`, `docs/IMPLEMENTATION_STATUS.md`, this file.
- **Tests run:** `tests/test_whatsapp_owner.py` 22 passed. Full `pytest` 239 passed, 17 skipped. `ruff check cfi tests apps scripts` passes. `apps/dashboard` `tsc --noEmit` passes.
- **Not run:** migration 0020 up/down on a scratch DB. The shared Postgres (127.0.0.1:56791) refused connections because Docker Desktop was not running; I did not start a container of my own. Re-run once it is up: `pgdb.ps1 new cfi_whatsapp_mig`, `alembic upgrade head`, `downgrade -1`, `upgrade head`, then `pgdb.ps1 drop`.
- **Not run:** dashboard E2E for the WhatsApp panel; any call to Meta; any Railway check.
- **Not verified live:** the Meta connection, webhook delivery from Meta, template approval and real message delivery. These need an owner to complete the setup.
- **Known limits:** the panel only shows role-appropriate actions in the UI; the API enforces roles. No Coexistence support. Pricing is linked to Meta, not hardcoded.
- **Next exact action:** run the migration test on the shared DB when Docker is up, then open the PR to `main` and check CI.

## 22. Growth slice (branch `feat/growth-by-design`, not merged)

- **Scope built:** feedback milestone prompts (10, 50, 100, 500, 1000; each reported once per owner, stored in `tenant_settings` key `growth_milestones_seen`); monthly summary from stored feedback counts and average rating (no invented numbers; empty months say `has_data: false`); public portal footer now links to the repo with the required "Powered by Coffee Feedback Intelligence" text.
- **Not built (owner scope decision):** win cards (need owner-chosen sharing and a verified-outcome data flow), opt-in registry counts and any data sharing (item 6, privacy approval pending), dashboard UI for milestones and the monthly summary (API only for now). The "experiment verification" item does not exist in the repo.
- **Changed:** `cfi/services/growth.py`, `cfi/api/routes/growth.py`, `apps/api/main.py` (router registration), `apps/customer-portal/src/Portal.tsx`, `tests/test_growth.py`, this file.
- **Tests run:** `tests/test_growth.py` 4 passed. Full `pytest`: 234 passed, 17 skipped, 13 failed. The same 13 `tests/test_whatsapp_owner.py` tests fail on a clean `origin/main` checkout in this venv (fresh install: FastAPI 0.124.4, SQLAlchemy 2.1.10), so they are not caused by this branch. CI on the PR decides. `ruff check .` passes. Portal `tsc --noEmit` passes.
- **Next exact action:** read CI on the PR. If the WhatsApp failures reproduce on CI too, pin the dependency versions that CI uses and fix them in a separate PR.

## 23. Team write requests over WhatsApp (branch `feat/team-write-approval`, not merged)

- **Scope:** team members with the analyst role or higher can send `request <text>` or `طلب <text>`. The text is stored as a pending request (max 500 characters). The owner approves or rejects it through `POST /api/v1/whatsapp/team-requests/{id}/decision`. Admins list requests at `GET /api/v1/whatsapp/team-requests`. Approval changes status only. No action runs, because no team action exists yet.
- **Changed:** `cfi/db/models.py` (`WhatsAppTeamRequest`), migration `0022_whatsapp_team_requests`, `cfi/services/team_whatsapp.py`, `cfi/api/routes/whatsapp_owner.py`, `tests/test_team_write_approval.py`, this file.
- **Tests run:** `tests/test_team_write_approval.py` 5 passed. Full pytest 290 passed, 17 skipped. `ruff check .` passes.
- **Not run:** migration 0022 up and down on a real Postgres. Only SQLite `create_all` ran in tests.
- **Next exact action:** verify migrations 0021 and 0022 on a scratch database, then decide whether any team action should exist before approval rules are extended to it.

### 2026-12-17 — Dashboard Experience V2 product review
- Branch / commit: `feat/dashboard-experience-v2`, based on `origin/feat/staff-pwa` at `3f4125895e1226e550c1e7255b62fa073b70f233`; changes remain uncommitted in the isolated worktree `C:\talal\rafiq-dashboard-v2`.
- Scope: inspect the owner dashboard, add tenant-scoped database-backed overview analytics, redesign the overview for desktop/mobile and Arabic RTL, generate synthetic review data, and capture a local product review. No Cilantro files/worktree were opened or modified.
- Files changed: `apps/api/main.py`, `cfi/api/routes/dashboard.py`, `apps/dashboard/src/App.tsx`, `apps/dashboard/src/i18n.ts`, `apps/dashboard/src/styles.css`, `tests/test_dashboard_summary.py`, `scripts/generate_dashboard_demo.py`, `docs/reviews/DASHBOARD_EXPERIENCE_V2.md`, `docs/IMPLEMENTATION_STATUS.md`, this handover. Local `output/playwright/` screenshot/CSV artifacts are Git-ignored.
- Tests run and exact results: `.venv\Scripts\python.exe -m pytest tests/test_dashboard_summary.py tests/test_synthetic_e2e_pipeline.py -q` — 2 passed; `.venv\Scripts\ruff.exe check cfi/api/routes/dashboard.py tests/test_dashboard_summary.py apps/api/main.py` — passed; `npm run build` from `apps/dashboard` — passed. `npm ci` completed and reported two high-severity dependency advisories. Playwright CLI review: desktop width 1440/1440; mobile English 390/390; mobile Arabic `dir=rtl`, `lang=ar`, width 390/390. API import accepted 96 synthetic records; quality validation accepted 96; dashboard summary observed 96 total/validated, average 3.48, 90 in 30-day window, branches 31/30/29, one open action. Initial guest page logged two unauthenticated `/auth/session` 401 responses; data loaded after connecting the development API key.
- CI run URL and conclusion: none; no PR was opened.
- Deployment status: local only. API `http://127.0.0.1:8100`, Vite dashboard `http://127.0.0.1:5176`, isolated ignored SQLite DB `rafiq-v2-demo.db`; no Railway/external hosting.
- Risks / decisions: summary figures are database-backed and tenant-filtered; validated feedback alone feeds branch/trend/word breakdowns; recurring terms are unclassified word counts. The list has no filters yet. Full business-owner, customer, staff PWA, analyst, and role-specific journey review is incomplete. The npm dependency audit reported two high findings and was not remediated in this UI slice.
- Review evidence: `docs/reviews/DASHBOARD_EXPERIENCE_V2.md`; screenshots and reproducible CSV under ignored `output/playwright/`.
- Next exact action: review this feature branch and complete the customer/staff/analyst and role-by-role V2 walkthrough; then run the relevant full CI checks before opening a draft PR.

### 2026-12-17 — Agent-Native Rafiq and action board
- Branch and base: feat/dashboard-experience-v2 at 3f4125895e1226e550c1e7255b62fa073b70f233 in C:\talal\rafiq-dashboard-v2. Local changes are uncommitted.
- Scope and files: START_HERE.md, AGENTS.md, .agents/skills/rafiq-business-developer/SKILL.md and docs/product/AGENT_NATIVE_RAFIQ.md define the setup and ongoing improvement workflow. Dashboard changes in ActionLoopPanel.tsx, App.tsx, i18n.ts and styles.css add a persisted action board, linked feedback drafts, an overview attention panel and grouped workspace navigation.
- Verification: npm --prefix apps/dashboard run build passed. .venv\Scripts\python.exe -m pytest tests/test_dashboard_summary.py tests/test_synthetic_e2e_pipeline.py tests/test_action_tasks.py -q yielded 9 passed and one Starlette httpx deprecation warning. Local Playwright passed evidence draft → approval → branch task → done → verified and confirmed populated lanes with document widths of 1440 desktop and 390 Arabic RTL mobile.
- Review evidence: docs/reviews/DASHBOARD_EXPERIENCE_V2.md links to the final browser captures under the ignored output/playwright directory. The review workspace uses synthetic records and the local SQLite database. No CI, PR, merge or external deployment occurred.
- Risk and next action: add server-enforced branch membership and named assignee/reviewer transitions alongside existing role routing. Persist the approved onboarding plan as tenant data before automating scheduled proposals.

### 2026-12-17 — Rafiq workspace visual redesign
- Branch and base: feat/dashboard-experience-v2 at 3f4125895e1226e550c1e7255b62fa073b70f233, local uncommitted worktree C:\talal\rafiq-dashboard-v2.
- Design: docs/product/RAFIQ_WORKSPACE_DESIGN.md covers layout, responsive behavior and the implementation order.
- Scope: apps/dashboard/src/Workspace.tsx, App.tsx, ActionLoopPanel.tsx, styles.css and i18n.ts implement the visual redesign, briefing, inbox, board evidence drilldown and bilingual layouts. cfi/api/routes/feedback.py adds scoping-preserving filters and a tenant-scoped evidence detail endpoint. cfi/api/routes/dashboard.py aligns reporting to UTC date buckets and adds persisted task counts. tests/test_dashboard_summary.py verifies the new read paths and isolation.
- Verification: npm --prefix apps/dashboard run build passed. .venv\Scripts\python.exe -m pytest tests/test_dashboard_summary.py tests/test_synthetic_e2e_pipeline.py tests/test_action_tasks.py -q yielded 9 passed and one Starlette httpx deprecation warning. Ruff passed for both backend route modules and test_dashboard_summary.py. Chromium Playwright verified reporting periods, overview and board evidence links, inbox filtering and pagination, evidence-linked draft, populated board and 1440 px English desktop / 390 px Arabic RTL without horizontal overflow.
- Evidence: docs/reviews/DASHBOARD_EXPERIENCE_V2.md links the current workspace screenshots. Local Vite at http://127.0.0.1:5176 and API at http://127.0.0.1:8100 use the synthetic SQLite workspace. No CI, PR, merge or external deployment.
- Next exact action: add authenticated per-branch membership, named execution and verification assignments and phase transition audit before enabling person-level routing. The current branch filter is for navigation.

### 2026-12-17 — Quality Journey and discovery handoff
- Branch / base: feat/dashboard-experience-v2, based on 3f4125895e1226e550c1e7255b62fa073b70f233. Uncommitted isolated worktree C:\talal\rafiq-dashboard-v2.
- Scope and files: Workspace.tsx, App.tsx, ActionLoopPanel.tsx, ResearchHandoff.tsx, i18n.ts and styles.css add the four quality chapters, focused workflow and mobile evidence view. cfi/api/routes/discovery.py, cfi/db/models.py, apps/api/main.py, cfi/api/routes/privacy.py and migration 0028_discovery_briefs persist, scope, export and erase the owner handoff. tests/test_discovery.py covers required provenance, owner and viewer authorization, tenant isolation, update and privacy lifecycle. START_HERE.md, the Rafiq business developer skill, the discovery handoff guide and the quality journey storyboard document the agent workflow.
- Verified: npm --prefix apps/dashboard run build passed. .venv\Scripts\python.exe -m pytest tests/test_dashboard_summary.py tests/test_synthetic_e2e_pipeline.py tests/test_action_tasks.py tests/test_discovery.py -q yielded 10 passed and one dependency deprecation warning. Ruff for discovery, privacy, migration and discovery tests passed. SQLite scratch migration ran upgrade head, downgrade 0027_feedback_threads, upgrade head successfully.
- Browser evidence: Playwright verified the quality chapters, focus on the next action, evidence detail, source handoff and 390 px Arabic RTL width. A separate mobile walkthrough verified linked draft → owner approval → assign branch task → record work → verify. Current screenshots are linked from docs/reviews/DASHBOARD_EXPERIENCE_V2.md.
- Local demo: API 8100, dashboard 5176, synthetic SQLite. No real business or competitor collection took place. No CI, PR, merge or external deployment.
- Next exact action: confirm the prospective owner's business goals, approved source scope and named competitors before running a real discovery. For product development, implement authenticated person-level branch responsibility and approved collection scheduling.

### Bilingual Quality Journey visual map
- Branch and base: feat/dashboard-experience-v2 at 3f4125895e1226e550c1e7255b62fa073b70f233, uncommitted in C:\talal\rafiq-dashboard-v2.
- Scope: Workspace.tsx and styles.css add four phase illustrations using color, icon, sequence number and a desktop connector. i18n.ts and App.tsx keep the explicit language selection above the workspace default and translate each label and action prompt.
- Verified: npm --prefix apps/dashboard run build passed. Playwright confirmed English and Arabic layout and reading order at 1440 and 390 px, Arabic at 320 px, phase selection, no horizontal overflow and the language preference after reconnecting. Screenshots are linked from docs/reviews/DASHBOARD_EXPERIENCE_V2.md.
- Branch review on the synthetic API and Vite workspace. No CI, PR, merge or external deployment. No new workflow or data model risks.
- Next action: include both desktop and mobile captures in the owner review.

### Authorized research and main integration
- Rebased the bilingual dashboard onto origin/main at 1d0d7c1. Preserved the existing competitor comparison, source approval, AI choice, customer care and tenant privacy routes. The discovery migration follows 0030_issue_origin as 0031_discovery_briefs.
- Implemented authenticated POST /api/v1/settings/discovery/run, tenant-scoped first-party connector polling, approved competitor page checks, separated evidence and source outcomes, and a bilingual owner report with a real sample, proposed change and measurement method. Main implementation is in discovery.py, discovery_research.py, competitor_collection.py, connector_scheduler.py and ResearchHandoff.tsx. Quality Journey and local demo entry are in App.tsx and Workspace.tsx.
- Verification: focused connector/research/dashboard pytest passed 32; full pytest passed 408, skipped 17 (local PostgreSQL suite unavailable); final dashboard and portal build and focused Ruff passed. SQLite upgrade head passed. Chromium on port 5176 verified the local demo loads with 97 business records and 12 separate synthetic rival opinions, persisted research, evidence navigation and 390 px RTL. Actual browser captures are linked from the review.
- The local sample contains no real provider credentials or live competitor collection. The authorized-source integration used HTTP fixtures. The next chat can run a real owner-approved discovery using docs/reviews/RAFIQ_DEMO_CHAT_HANDOFF.md.
- Local API 8100 / dashboard 5176. No Railway change. GitHub release and CI status should be checked against the pushed commit; local tests are separate verification.
- Final browser suite: scripts/run_e2e.py with the checkout on PYTHONPATH passed 16 tests. The final research mobile screenshot was verified separately after collapsing secondary problem details. The dashboard build passed after that rendering change.


## R&D skill integration — 2026-12-17
- Branch: `feat/rafiq-rd-skills`. Adds `.agents/skills/product-rd/` and `.agents/skills/rafiq-rd/`, including brand reference, SVG, HTML report template, agent metadata and attribution files. AGENTS.md routes R&D requests to these skills.
- The GitHub text-file interface cannot upload the supplied PNG binary; metadata uses the supplied SVG for both icon sizes. Original ZIP archives are not committed. No runtime integration, deployment or automated tests performed in this session.
- Next: review the PR, verify agent discovery and sample research output, run CI, then merge with owner approval and synchronize Cilantro demo.


## Rafiq Manager routing — 2026-12-17
Branch `feat/rafiq-manager-routing`: adds manager skill, default business-owner routing in AGENTS.md and explicit Claude Code loading, context index and product documentation. No runtime code or deployment changes. Remote text edits only; no local tests or live agent acceptance run. Next: review PR and CI, then verify routing and skill announcements in the Cilantro local demo.
