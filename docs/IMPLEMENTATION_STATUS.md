# Implementation Status

This page distinguishes working code from planned product scope. It is updated as code lands.

## Implemented in the current core-platform branch
- FastAPI application with tenant API-key authentication and tenant-scoped feedback/issue/analysis queries.
- SQLAlchemy persistence models for tenants, feedback, collection runs, analysis runs, issues and QR targets.
- Authorized CSV ingestion with size cap, permission confirmation, row-level validation and import manifest.
- Batch collection preserves raw payloads, records safe row-level failure reasons, normalizes timezone-naive timestamps to UTC, and detects repeat source IDs.
- Separate quality validation and deterministic baseline analysis; no AI semantics are claimed by the baseline.
- Optional Gemini Flash analysis and read-only OpenAI assistant with deployment enablement and per-request external-processing confirmation.
- Dynamic QR target creation, QR PNG generation, and anonymous customer portal.
- React dashboard with authorized CSV import, QR creation/preview, improvement-action creation/resolution, feedback/insights/assistant views; customer portal build pipeline.
- Alembic migration framework and initial schema migration; production startup no longer calls `create_all`.
- Issue status/priority values constrained by Pydantic schemas.
- Unit tests for collection/quality/analysis separation, tenant scoping, auth fallback and issue validation.

## Not yet production-complete
- Full integration test run and CI result for this branch (must be verified before merge).
- Database row-level security, user identity, invitations, RBAC, MFA and API-key rotation UI.
- Durable queue, workers, scheduler, retries, incremental connector cursors and signed webhooks.
- Official OAuth integrations and provider verification.
- Per-tenant AI consent persistence, budgets, usage metering, idempotent analysis freshness and async assistant jobs.
- Assistant citations validation, conversation history, approval workflow and provider failover.
- QR printable PDF templates, survey customization, abuse/rate limiting, accessibility and E2E portal coverage.
- Customer/order/product/branch management APIs and consent workflows.
- Local Agent credential vault, support registry/Telegram and Railway deployment automation.
- E2E/browser tests, backup restore, security testing and production observability.

## Required release gate
Do not deploy production until `alembic upgrade head`, database backup/restore, tenant-isolation tests,
secret/dependency scanning, API rate limits, and end-to-end import → quality → analysis → dashboard tests
have been completed and reviewed.
