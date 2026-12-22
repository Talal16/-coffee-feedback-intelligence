# Implementation Status

This page distinguishes implemented and tested code from planned product scope.

## 2026-12-22 · Branch review, not deployed

On `review/qr-controls` based on `33876b6`, owner/admin QR pause and resume,
per-tenant public rate-limit buckets, and plugin LF checkout rules passed local tests.
Branch outcome measurement also requires ten numeric ratings per period and exposes the rated and total validated counts separately. The review branch flags new, missing or sparse rating sources and discrepancies between raw and baseline-weighted rating directions. API consumers must handle review_source_mix.
See [handover](HANDOVER.md) and [QR lifecycle](product/QR_FEEDBACK.md).
No client data was connected. Production readiness remains open under [#5](https://github.com/Talal16/-coffee-feedback-intelligence/issues/5).

## Public hub, Business X-Ray and skill installer (2026-12-18)

- Implemented and tested: bilingual static hub, local X-Ray report, skill registry, installer with approval, integrity check, rollback and removal. See [HUB.md](product/HUB.md).
- Installing the X-Ray skill was tested with Claude Code only. Codex and Antigravity use documented folders that have not been tried.
- Not done: hosting, payments, customer sign-in on the hub, founder workspace, Value Engine and Radar.

## Quality Journey and authorized research

- The bilingual dashboard follows Feedback, Intelligence, Action and Improvement. It includes a tenant-scoped evidence inbox, a database-backed overview, an action board and a research handoff with before/after measurement guidance.
- Research runs use authorized, due business connectors and confirmed competitor pages through their existing collection paths. The report keeps first-party evidence apart from competitor context, shows source outcomes and links customer records. The synthetic local review exercised the UI. Provider responses were verified with fixtures. Real source access requires owner configuration.

## Implemented on main
- FastAPI API with tenant API-key authentication and tenant-scoped feedback, issue, analysis, jobs, catalog, customer and order operations. Managed API keys are stored as SHA-256 hashes, support expiry/revocation and carry viewer/analyst/admin/owner roles enforced centrally; static environment keys remain owner-level bootstrap credentials. Authenticated API calls and signed inbound webhook deliveries use tenant-wide atomic request limits (default 300/minute); QR submissions retain a separate per-IP/per-target limiter.
- SQLAlchemy models and Alembic migrations for tenant data, feedback, collection runs, analysis runs, issues, QR targets, durable analysis jobs, branches and products.
- Production startup does not call create_all; Docker Compose runs migrations as a one-shot release dependency before API and worker.
- Authorized CSV and XLSX ingestion with 5 MB and 10,000-row caps, required headers, explicit permission confirmation, raw-payload retention, row-level validation and stable source-ID deduplication. XLSX formulas and macro-enabled files are rejected. Signed inbound webhooks use per-tenant HMAC-SHA256 secrets, a timestamp replay window, payload limits and the same idempotent collection pipeline.
- Separate quality validation and deterministic baseline analysis; newly accepted quality records enqueue background analysis.
- Database-backed worker queue with tenant-scoped deduplication, PostgreSQL SKIP LOCKED claims, leases, retry backoff, terminal failure and a worker CLI. Baseline analysis streams records and bounds returned evidence samples.
- API to enqueue jobs and retrieve status; readiness endpoint exposes aggregate database/queue health without tenant content.
- Optional Gemini analysis and read-only OpenAI assistant require deployment-level enablement, explicit per-tenant opt-in, per-request confirmation, and a tenant-scoped monthly request budget (0–10,000); new tenants default to disabled. Budget counts provider attempts, not tokens or currency.
- Business branch and product create/list/update APIs and dashboard catalog forms; QR targets must reference active catalog records owned by the same tenant. Tenant-scoped customer/order APIs support pseudonymous external references, explicit consent state, idempotent external IDs, validated branch/product/customer ownership, and server-calculated decimal totals.
- Improvement actions validate that linked evidence belongs to the same tenant. Append-only tenant audit events cover catalog, issue, customer consent, order and AI governance changes. Matching tenant subscriptions enqueue signed outbound webhook events in the same transaction; the worker delivers with bounded timeouts, DNS/IP destination checks, HMAC signatures, durable leases, exponential retries and delivery history. Tenant data export and explicitly confirmed permanent deletion endpoints include audit and webhook records; deletion is blocked while worker jobs are running.
- Dynamic QR target creation, QR PNG generation, anonymous customer portal with atomic per-IP/QR rate limiting, React dashboard and Docker packaging.
- Installable synchronous Python SDK covers feedback, analysis jobs, customers/orders, issues, catalog and outbound webhook management; API errors preserve HTTP status, detail and headers. CI covers backend migrations/tests/lint, Railway IaC type-check, independent SDK tests/lint, both frontend builds, Docker image build, Compose validation and backup/restore shell safety checks.

## Current release validation
PR #4 was merged to main at `5c91aaf4fc2a855dba476611d9dc0f9661b52bf2`. Its PR CI run passed all six jobs, including backend tests, Alembic migration, Ruff, SDK tests/lint, Railway IaC TypeScript check, both frontend builds, Docker image build and Compose validation. The merge-commit CI run should still be checked separately before a production deployment.

## In review — PR #7
[PR #7: atomically complete analysis worker jobs](https://github.com/Talal16/-coffee-feedback-intelligence/pull/7) contains a reliability fix not yet merged to `main`:
- Analysis result insertion and job acknowledgement now share one database transaction.
- Completion is conditional on the job still being `running` and owned by the completing worker, fencing workers whose lease has been reclaimed.
- Regression tests cover normal worker execution, stale lease ownership, and transaction rollback when result serialization fails.
- CI run [47345430450](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47345430450) passed all six jobs; Python reports 63 passed tests and Ruff passed.
- This narrows the duplicate-result crash window for the deterministic database-backed analysis handler. It is not a claim of exactly-once processing for all handlers or external side effects.

## Remaining production gaps
- Official OAuth connectors, provider-specific webhook adapters/verification and incremental connector cursors. Generic signed inbound and tenant-configured outbound webhook transports plus a synchronous Python SDK are implemented; receiver-specific adapters and async SDK remain pending.
- Ownership transfer and fine-grained custom permissions remain open. Human identity is implemented: Google OpenID Connect sign-in for allow-listed emails, server-side sessions, CSRF on cookie writes, and single-use, expiring, role-bound invitations (see the 2026-12-08 section). MFA is delegated to the user's Google account and is not implemented by CFI. Real Google OAuth and a cross-site Railway deployment are not yet verified. API-key roles, expiry and revocation are implemented, as are tenant-level external AI consent and request-count budgets.
- Distributed abuse detection, IP reputation controls and configurable per-route limits; egress firewall/DNS pinning and deletion audit retention.
- Per-tenant token/currency usage metering, async external AI, provider failover and validated assistant citations.
- Concurrency-safe insight refresh and full at-least-once/idempotency review under PostgreSQL process crashes, concurrent workers, and future external side effects remain pending; PR #7 addresses only the atomic database completion path described above.
- POS-specific order/transaction adapters, reconciliation, and consent-aware downstream processing; pseudonymous customer and order ingestion APIs are implemented.
- QR printable PDF templates, survey customization and an accessibility audit remain open. Browser E2E now covers import → quality → analysis → action → verify (English and Arabic), session-based data access, and invitations; a human review of the per-screen screenshots has not been done.
- PostgreSQL custom-format backup and guarded restore scripts with checksum/archive verification are available; encryption, off-site storage, scheduling, retention and verified restore drills remain outstanding.
- Railway Infrastructure-as-Code defines managed PostgreSQL, API with Alembic pre-deploy migration/readiness check, database-backed worker, dashboard and customer portal. Railway owner onboarding, referral handoff, secret preservation, domain/CORS configuration and cost-approval runbook are documented; the dashboard links to the supplied referral offer. No live Railway project has been provisioned or deployed because owner account authentication and project approval are required. Local Agent credential vault, support registry/Telegram and scoped sync remain pending.
- Verified backup/restore drills, managed encrypted off-site backups, dependency/secret scanning, security testing and production observability/alerts.

## Release gate
Do not deploy production until current-head CI passes, backup/restore is verified, tenant isolation and worker crash/retry behavior are reviewed, public endpoints are rate-limited, secrets and dependencies are scanned, and end-to-end import → quality → worker → dashboard flows are tested.


## In review — focused tenant-isolation regression slice
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/10
- Added a two-tenant IDOR regression test for issue updates, customer consent changes, QR image access, outbound webhook delivery listing/retry, and API-key revocation.
- Dashboard now clears tenant-scoped in-memory state when the API key changes, aborts the previous workspace load, and suppresses stale load/assistant/QR/export responses.
- Added `docs/security/TENANT_ISOLATION_REVIEW.md` describing inspected routes, observed controls, limits and unresolved release risks.
- CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47397502659 — all 6 jobs passed; 62 backend tests passed; Ruff passed; dashboard, customer portal, SDK, Docker and Railway IaC checks passed.
- CI exposed an upstream dependency-range issue: unconstrained FastAPI resolved to 0.165.1, whose telemetry middleware failed against the resolved OpenTelemetry API during TestClient requests. Constraining FastAPI to the 0.115 minor line resolved it; CI now uses FastAPI 0.115.14 / Starlette 0.46.2.
- This is a focused source review, not a complete tenant-isolation certification. Browser/cache boundaries, database-level tenant constraints, worker/deletion races, proxy trust, DNS rebinding and production configuration remain unverified.


## Implemented — outbound webhook DNS pinning (PR #12)
- Outbound delivery resolves the host immediately before sending and connects to a validated public IP literal.
- Original hostname is retained for HTTP Host and TLS SNI/certificate verification.
- Mixed public/private DNS answers are rejected; redirects and environment proxy inheritance remain disabled.
- Added DNS pinning and mixed-answer regression tests plus docs/security/OUTBOUND_WEBHOOK_SSRF.md.
- PR: https://github.com/Talal16/-coffee-feedback-intelligence/pull/12
- CI on the original PR head passed all 6 jobs, including 64 backend tests, Ruff, dashboard, customer portal, SDK, Docker and Railway IaC. The branch is being reconciled with the merged tenant-constraint changes; CI must be rerun on the reconciled head before merge.
- Real external receiver interoperability and production egress controls remain staging tasks.


## PostgreSQL verification — tenant deletion versus worker claims

- Added `tests/test_postgres_tenant_deletion_races.py`, which uses a dedicated `cfi_test` PostgreSQL database and synthetic tenant/job rows.
- The tests exercise both lock orderings used by the current implementation: a worker obtains the job row lock first and deletion waits/observes the committed `running` state; deletion obtains the row lock first and a worker's `SKIP LOCKED` claim cannot take the job until the deletion transaction releases it.
- CI now starts an ephemeral PostgreSQL 16.16 service for the Python job and sets `CFI_TEST_POSTGRES_URL`; the tests are skipped outside that explicit test-database configuration.
- The review exposed a real webhook race: deletion previously locked only deliveries already marked `delivering`, leaving pending/retrying rows claimable by the sender while deletion proceeded. The deletion path now locks **all** tenant webhook deliveries before checking for active sends. PostgreSQL tests cover both lock orderings for analysis jobs and outbound webhook deliveries. This does not certify process-kill recovery, external side-effect idempotency, or every resource in the full deletion workflow; those remain open under issue #5.
- Latest PR head includes both analysis-job and webhook-delivery lock orderings. CI: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47411418954 — all 6 jobs passed; Python reported 70 passed tests; Ruff, dashboard, customer portal, SDK, Docker, and Railway IaC passed.
- PR #13 was merged into `main` on 2026-12-05. This evidence does not certify production deletion recovery, process-kill/retry behavior, receiver-side idempotency, or every tenant-owned resource.


## Implemented — webhook crash recovery and lease fencing (PR #15)
- Expired webhook delivery leases are bounded by the configured attempt limit; exhausted deliveries become terminal failures.
- Success/failure acknowledgement updates are conditional on the current lease owner, and transport exception details are redacted to the exception class.
- Delivery is at-least-once and receivers should deduplicate on `X-CFI-Delivery`.
- PR #15 was merged into `main` on 2026-12-05 after synchronization with PR #13; all six CI jobs passed on the synchronized head.


## Implemented — AI governance role boundary (PR #16)
- Reads and updates of AI governance settings require the admin role; viewer and analyst roles are denied.
- PR #16 was merged into `main` on 2026-12-05 after its synchronized head passed all 6 CI jobs.


## Implemented — API response cache isolation (PR #17)
- All `/api/v1/` responses receive `Cache-Control: no-store` to prevent reuse of tenant-scoped API responses across browser or intermediary caches.
- This is defense in depth and does not replace tenant authorization/filtering.
- PR #17 was merged into `main` on 2026-12-05 after its synchronized head passed all 6 CI jobs.


## Implemented — assistant validated-evidence boundary (PR #18)
- Assistant context includes only `validated` feedback for the authenticated tenant; pending, quarantined and foreign-tenant records are excluded.
- Provider-mocked tests verify the evidence boundary and mark feedback as untrusted data. No external AI provider is called.
- PR #18 was merged into `main` on 2026-12-05 after its synchronized head passed all 6 CI jobs.


## In review — PostgreSQL webhook worker recovery tests (PR #20)
- Adds PostgreSQL-only tests for expired-lease recovery, terminal failure at the attempt limit, and concurrent workers claiming distinct deliveries with `SKIP LOCKED`.
- CI runs the backend suite against SQLite fixtures plus a dedicated PostgreSQL 16.16 `cfi_test` service for row-lock tests.
- Outbound webhook semantics remain at-least-once; receivers must deduplicate with the stable `X-CFI-Delivery` ID. The tests do not contact an external receiver.
- Local backend suite after sync with PRs #13 and #15–#18: 78 passed with PostgreSQL 16.16; Ruff passed. Synchronized PR #20 CI run 47447187875 passed all 6 jobs, including the encrypted backup restore and PostgreSQL webhook race suites.
- PR #20 merged into `main` on 2026-12-05. This validates lease recovery, retry exhaustion and concurrent row claims in an isolated PostgreSQL service; receiver-side idempotency and full tenant resource matrix remain open.

## Implemented — encrypted PostgreSQL backup artifact path (PR #19)
- Backup artifacts use age encryption, SHA-256 checksums and a credential-free manifest; optional rclone upload requires per-run confirmation.
- Restore decrypts to a protected temporary archive, verifies it, then removes it. Plaintext legacy restore requires explicit opt-in.
- CI run 47446688562 passed all 7 jobs, including encrypted backup and restore of a synthetic row into a separate PostgreSQL 16 database.
- PR #19 merged to `main` on 2026-12-05. No production DB, remote storage, recovery-key ceremony, schedule, retention policy or operational RPO/RTO was configured; those remain release gaps.


## Shipped 2026-12-08 — owner setup through invitations (#54–#68, invitations PR)

Each item is merged to `main` unless marked otherwise. CI evidence is listed where it was recorded.

- **#54** owner feature switches, monitoring summary, setup status and runbook.
- **#55** owner onboarding line, attribution files (`LICENSE`, `NOTICE`, `docs/CREATOR.md`, `docs/CONTACT.md`) and a blocking CI attribution check.
- **#56** S06 owner setup screen. **#57** owner prompts in `START_HERE.md` (Arabic and English).
- **#58** persisted owner language (tenant setting, migration 0016, `/settings/language`, dashboard).
- **#59** guided owner setup flow (Arabic and English). **#60** analyst coordination endpoint (`POST /analysis/coordinate`) for the Data Analysis agent; no external AI call.
- **#61** action outcome verification (direction-aware; claims are always `correlation`) and an outreach approval gate. CFI never sends outreach; approvals are recorded only.
- **#62** S08 release gates and rollback plan (`docs/operations/RELEASE_GATES.md`, `ROLLBACK_PLAN.md`).
- **#63** fix: outcome verification accepts the API's `increase`/`decrease` directions.
- **#64** G1: Playwright browser E2E for import → quality → analysis → action → verify, run in CI as the `e2e` job, with a screenshot artifact.
- **#65** G2: Arabic and English audit fixes (customer portal in Arabic; insight text translated; Arabic analyst summary; per-screen Playwright screenshots). Both CI failures on this PR were fixed before merge.
- **#66** tenant creation and language inserts made race-safe (savepoint, then read the winner's row); E2E back on parallel workers (2 in CI).
- **#67** FastAPI 0.124 / Starlette 0.50 (clears PYSEC-2026-1942 from `pip-audit`).
- **#68** Google OIDC sign-in for allow-listed emails: RS256 id_token verification against Google's JWKS (aud, iss, nonce, email_verified, exp), PKCE and state, hashed server-side session tokens, SameSite=None Secure cookie for cross-site dashboard and API, session CSRF token returned in the `/auth/session` body, per-workspace allow-list with fail-closed sign-in for ambiguous emails, dashboard sign-in and sign-out, and session-based data access with an E2E. CI: 22 checks green on `91fd004`.
- **Invitations PR** (branch `feat/invitations`): single-use, expiring, role-bound invites bound to a verified email; token hashes only; conditional-update acceptance; identical failure response for invalid, expired, used, revoked and mismatched links; owner-only admin role; audit events; dashboard create, copy, revoke and list (Arabic and English) and an accept page; E2E for create, revoke and the accept page. Migration 0019.

### Still open at the end of this section
- Real Google sign-in and invitation acceptance are not exercised against Google. The accept callback is covered by pytest with a mocked JWKS and token exchange.
- A cross-site Railway deployment (dashboard and API on separate `*.up.railway.app` hosts) is not verified in a browser. Browsers that block third-party cookies may refuse the session cookie; see `docs/operations/GOOGLE_SIGN_IN.md`.
- Write controls are not hidden per role; the API returns 403 and the UI shows the error.
- pip-audit still reports Starlette findings that need Starlette 1.x, which needs FastAPI 0.165 or later. Not done.
- Ownership transfer, custom permissions and a human review of the screenshot artifacts remain open.

## In progress — WhatsApp owner channel (branch `feat/whatsapp-owner-channel`, PR not yet merged)

Built and covered by tests with a mocked Graph API. **Not merged, and the live Meta connection is NOT verified** until an owner connects their own number.

- Backend: `cfi/services/whatsapp_graph.py` (Cloud API client), `cfi/services/whatsapp_owner.py` (opt-in, 24-hour window, approval gate, rate limit, idempotency, status webhook, inbound handling), `cfi/api/routes/whatsapp_owner.py` (`/api/v1/whatsapp`).
- Data: migration `0020_whatsapp_owner_channel` (contacts, messages, templates, standing rules).
- Dashboard: `apps/dashboard/src/WhatsAppPanel.tsx` (status, contacts and opt-in, templates, rules, message log, approve or reject), with Arabic strings in `i18n.ts`.
- Setup flow: `.agents/skills/cfi-business-analyst/SKILL.md` and `START_HERE.md`. Design and owner steps: `docs/integrations/WHATSAPP_OWNER_CHANNEL.md`.
- Tests: `tests/test_whatsapp_owner.py` (22 tests, no real Meta calls). Full `pytest` and `ruff` pass locally.
- Not done: migration up/down on a scratch database (shared Postgres was not running); E2E for the new panel; any live Meta, Railway or webhook verification.
