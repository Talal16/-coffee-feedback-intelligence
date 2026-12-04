# Implementation Status

This page distinguishes working code from planned product scope. It is updated as code lands.

## Implemented in the current hardening branch
- FastAPI application with tenant API-key authentication and tenant-scoped feedback, issue and analysis queries.
- SQLAlchemy persistence models for tenants, feedback, collection runs, analysis runs, issues and QR targets.
- Alembic migration framework and initial schema migration; production startup does not call `create_all`.
- Authorized CSV ingestion with a 5 MB size cap, explicit permission confirmation, required-header checks, a 10,000-row cap and row-level validation.
- Batch collection preserves raw payloads, records safe row-level failure reasons, normalizes timezone-naive timestamps to UTC, detects repeat source IDs and uses savepoints to isolate concurrent duplicate conflicts.
- Database uniqueness constraints enforce tenant/source/external-ID and content-hash uniqueness.
- Feedback API retries with a stable external ID return an idempotent `already_received` result instead of a misleading validation error.
- Separate quality validation and deterministic baseline analysis; the baseline does not claim semantic AI classification.
- Dashboard insight retrieval automatically refreshes the free deterministic baseline when new validated feedback makes the previous analysis stale. Dashboard loads never send customer data to an external provider.
- Optional Gemini Flash analysis requires deployment enablement and explicit per-request confirmation; output evidence IDs are restricted to records in the submitted batch.
- Read-only OpenAI assistant requires deployment enablement and explicit per-request external-processing confirmation.
- Dynamic QR target creation, QR PNG generation, and anonymous customer portal.
- React dashboard with CSV import, QR creation/preview, improvement-action creation/resolution, feedback/insights/assistant views.
- Docker image and Docker Compose validation in CI.
- Tests cover collection/quality/analysis separation, tenant boundaries, raw-payload retention, duplicate handling, partial imports, CSV permission/schema checks, idempotent feedback retries, issue validation and dashboard insight freshness.

## CI status
Current-head checks must be verified before review or merge. Earlier green checks do not certify later commits.

## Not yet production-complete
- Durable asynchronous workers/queue, scheduler, retries and incremental connector cursors.
- Database row-level security, user identity, invitations, RBAC, MFA and API-key rotation UI.
- Official OAuth integrations and provider verification.
- Per-tenant AI consent persistence, budgets, usage metering, async external analysis and provider failover.
- Concurrency-safe insight refresh under simultaneous dashboard requests.
- Assistant citation validation, conversation history, approval workflow and broader data retrieval tools.
- QR printable PDF templates, survey customization, abuse/rate limiting, accessibility and browser E2E coverage.
- Customer/order/product/branch management APIs and consent workflows.
- Local Agent credential vault, support registry/Telegram and Railway deployment automation.
- Backup/restore drills, security testing, dependency scanning and production observability.

## Required release gate
Do not deploy production until current-head CI passes, database backup/restore is verified, tenant-isolation and concurrency tests are reviewed,
secret/dependency scanning and API rate limits are in place, and end-to-end import → quality → analysis → dashboard flows are tested.
