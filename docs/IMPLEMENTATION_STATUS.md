# Implementation Status

This page distinguishes working code from planned product scope. It is updated as code lands.

## Working foundation
- FastAPI application and health endpoint.
- SQLAlchemy persistence, SQLite development default, PostgreSQL driver dependency.
- Tenant-scoped API key authentication (per-deployment configuration; development-only fixed key fallback).
- Feedback ingestion API and immutable raw payload retention.
- Authorized CSV import endpoint with a 5 MB cap and explicit import permission confirmation.
- Dynamic QR target creation, QR PNG rendering, and anonymous mobile-first customer feedback portal.
- Tenant-scoped read-only GPT assistant endpoint with deployment-level external-AI enablement plus per-request confirmation; bounded evidence retrieval, no arbitrary SQL or mutation.
- Collection permission gate and run manifest.
- Separate quality validation and deterministic baseline analysis services.
- Issue create/list/update endpoints scoped by tenant.
- React dashboard foundation for feedback, latest analysis, connection state, and empty states.
- Initial unit tests for stage separation, permission gate, and tenant-scoped analysis.

## Not yet production-complete
- User identity, invitations, RBAC, MFA, API-key rotation UI, database row-level security.
- Durable queue, workers, scheduler, retries, incremental connector cursors, webhook signing.
- Official integrations and OAuth consent flows.
- Gemini Flash semantic analysis adapter, tenant-persisted AI consent, per-tenant budgets and usage metering.
- Durable asynchronous GPT assistant jobs, citations validation, conversation history, approval workflow, and provider failover.
- QR printable PDF templates, survey customization, abuse/rate limiting, accessibility and E2E portal coverage.
- Customer/order/product/branch management APIs and consent workflows.
- Local Agent, credential vault, support registry/Telegram, Railway deployment automation.
- E2E/browser tests, backup restore, security testing, production observability.
