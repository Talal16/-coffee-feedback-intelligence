# Implementation Status

This page distinguishes working code from planned product scope. It is updated as code lands.

## Working foundation
- FastAPI application and health endpoint.
- SQLAlchemy persistence, SQLite development default, PostgreSQL driver dependency.
- Tenant-scoped API key authentication (per-deployment configuration; development-only fixed key fallback).
- Feedback ingestion API and immutable raw payload retention.
- Collection permission gate and run manifest.
- Separate quality validation and deterministic baseline analysis services.
- Issue create/list/update endpoints scoped by tenant.
- React dashboard foundation for feedback, latest analysis, connection state, and empty states.
- Initial unit tests for stage separation, permission gate, and tenant-scoped analysis.

## Not yet production-complete
- User identity, invitations, RBAC, MFA, API-key rotation UI, database row-level security.
- Durable queue, workers, scheduler, retries, incremental connector cursors, webhook signing.
- Official integrations and OAuth consent flows.
- Semantic AI analysis, Gemini/OpenAI provider adapters, per-tenant opt-in, budgets.
- GPT assistant, retrieval/evidence query tools, approval workflow.
- QR code generation/print PDFs/customer portal and anti-abuse.
- Customer/order/product/branch management APIs and consent workflows.
- Local Agent, credential vault, support registry/Telegram, Railway deployment automation.
- E2E/browser tests, backup restore, security testing, production observability.
