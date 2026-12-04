# Implementation Status

This page distinguishes implemented and tested code from planned product scope.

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

## In review — PR #8 (stacked on PR #7)
[PR #8: PostgreSQL worker concurrency and lease tests](https://github.com/Talal16/-coffee-feedback-intelligence/pull/8) adds real PostgreSQL integration coverage, rather than relying on SQLite for locking semantics:
- Two concurrent workers claim two pending jobs and must receive distinct rows through PostgreSQL `SKIP LOCKED`.
- An expired lease is reclaimed by a new worker and increments the attempt counter.
- A worker whose lease was reassigned is fenced from persisting a stale result; the current owner can complete exactly one analysis row.
- CI provisions an isolated PostgreSQL 16 service for the Python job. CI run [47346161026](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47346161026) passed all six jobs; backend pytest reports 66 passed (including all 3 PostgreSQL integration tests) and Ruff passed.
- PR #8 targets PR #7's branch intentionally. Merge #7 first, then retarget #8 to `main`.
- These tests verify selected queue concurrency and lease paths; they are not a full production load test or proof of all failure modes.

## Remaining production gaps
- Official OAuth connectors, provider-specific webhook adapters/verification and incremental connector cursors. Generic signed inbound and tenant-configured outbound webhook transports plus a synchronous Python SDK are implemented; receiver-specific adapters and async SDK remain pending.
- Human user identity, invitations, MFA, ownership transfer and fine-grained custom permissions; API-key-level viewer/analyst/admin/owner roles, expiry and revocation are implemented. Tenant-level external AI consent and request-count budgets are implemented.
- Distributed abuse detection, IP reputation controls and configurable per-route limits; egress firewall/DNS pinning and deletion audit retention.
- Per-tenant token/currency usage metering, async external AI, provider failover and validated assistant citations.
- Concurrency-safe insight refresh and full at-least-once/idempotency review under PostgreSQL process crashes, concurrent workers, and future external side effects remain pending; PR #7 addresses only the atomic database completion path described above.
- POS-specific order/transaction adapters, reconciliation, and consent-aware downstream processing; pseudonymous customer and order ingestion APIs are implemented.
- QR printable PDF templates, survey customization, accessibility and browser E2E coverage.
- PostgreSQL custom-format backup and guarded restore scripts with checksum/archive verification are available; encryption, off-site storage, scheduling, retention and verified restore drills remain outstanding.
- Railway Infrastructure-as-Code defines managed PostgreSQL, API with Alembic pre-deploy migration/readiness check, database-backed worker, dashboard and customer portal. Railway owner onboarding, referral handoff, secret preservation, domain/CORS configuration and cost-approval runbook are documented; the dashboard links to the supplied referral offer. No live Railway project has been provisioned or deployed because owner account authentication and project approval are required. Local Agent credential vault, support registry/Telegram and scoped sync remain pending.
- Verified backup/restore drills, managed encrypted off-site backups, dependency/secret scanning, security testing and production observability/alerts.

## Release gate
Do not deploy production until current-head CI passes, backup/restore is verified, tenant isolation and worker crash/retry behavior are reviewed, public endpoints are rate-limited, secrets and dependencies are scanned, and end-to-end import → quality → worker → dashboard flows are tested.


## In review — PR #9 (stacked on PR #8)
[PR #9: disposable PostgreSQL backup/restore drill](https://github.com/Talal16/-coffee-feedback-intelligence/pull/9) adds a destructive-operation integration test against isolated PostgreSQL 16:
- Create a synthetic source table/row in a disposable database.
- Run `scripts/backup_postgres.sh` and verify custom-format archive, SHA-256 checksum and manifest.
- Verify `scripts/restore_postgres.sh` rejects a mismatched target database confirmation.
- Restore to a separate disposable database and query the restored row successfully.
- CI run [47347720003](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47347720003) passed all 7 jobs; Python suite reports 66 passed and Ruff passed; the backup-restore job completed end-to-end.
- This validates script mechanics against PostgreSQL 16 in CI only. It does not provide encryption, off-site storage, retention, scheduling, monitoring or a production restore drill.
- PR #9 targets PR #8's branch; merge #8 first, then retarget #9 to `main`.
