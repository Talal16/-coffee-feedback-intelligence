# Architecture Overview

Single monorepo: FastAPI API, React/TypeScript dashboard, customer portal, admin, shared contracts, ingestion/intelligence modules, local agent, deployment, tests, docs.

Runtime: PostgreSQL system of record; Redis queue/cache (not durable job truth); Python workers/scheduler; object storage for controlled raw payloads/exports; optional provider adapters. REST /api/v1, signed webhooks, tenant-aware auth, idempotency, rate limits, audit events.

Pipeline: Connectors → Collection → Staging → Quality validation → Validated store → Analysis → Insights/evidence → Issues/actions → Verification. Collection, Quality, Analysis have separate permissions and observable jobs.

Default data ownership: customer-owned Railway/self-hosted environment. Central lead registry is isolated and receives only consented signup data. Deployment guides must verify current Railway CLI, domain, volume, backup, and pricing behavior; never assume free hosting or automatic custom domains.