# API Reference

Base path: `/api/v1`. Protected routes require `Authorization: Bearer <tenant-api-key>`. In a customer's deployment configure `CFI_TENANT_API_KEYS=tenant-id=long-random-secret`. Development-only fallback is `dev-tenant-key` when APP_ENV=development. Never use that key in production.

## Health
- GET /health — liveness.
- GET /health/ready — database connectivity and aggregate queue counts; no tenant content.

## Signed inbound webhooks
- POST /webhooks/{tenant_id}/{source} — ingest an events array using a tenant-specific HMAC-SHA256 secret configured in `CFI_WEBHOOK_SECRETS=tenant-id=secret`. Sign `timestamp + "." + raw_request_body`; send `X-CFI-Timestamp` and `X-CFI-Signature: sha256=<hex>`. Timestamps outside a five-minute window are rejected; body limit is 1 MB and batch limit is 5,000 events. Every event must include a stable `external_id` for replay-safe deduplication.

## Feedback and ingestion
- POST /feedback — create one feedback record; stable source IDs make retries idempotent.
- GET /feedback?limit=50&offset=0 — tenant-scoped list.
- POST /imports/csv — authorized UTF-8 CSV import; multipart file, max 5 MB, 10,000 rows; requires permissions_verified=true.
- POST /imports/xlsx — authorized XLSX import; first worksheet only, max 5 MB, 10,000 rows and 30 columns; formulas and macro-enabled files are rejected.
- POST /collection/runs — register a source collection run; this registers a run only. Connector execution is not implemented.
- POST /quality/validate — validate pending feedback and quarantine invalid records. Newly accepted records enqueue a deterministic baseline job.

## Analysis and jobs
- POST /analysis/run — run deterministic baseline synchronously by default. Send `{"confirm_external_processing":true}` only when the tenant has authorized Gemini processing; deployment must also set `CFI_EXTERNAL_AI_ENABLED=true` and `GEMINI_API_KEY`. Only validated records (up to 200) are sent.
- POST /analysis/jobs — enqueue a tenant-scoped deterministic baseline job; returns HTTP 202 and job ID.
- GET /analysis/jobs/{job_id} — retrieve job status for the authenticated tenant only.
- GET /insights/latest — latest tenant analysis result; refreshes a stale deterministic baseline synchronously.

Background jobs use a database-backed queue, retry policy and worker lease. Start a worker with `cfi-worker --poll-seconds 3`; see [Background Workers](operations/BACKGROUND_WORKERS.md). External AI is never invoked by a background job.

## Privacy and tenant data
- GET /privacy/export — download a JSON export of all tenant-owned data, including raw feedback payloads.
- DELETE /privacy/data?confirm=true — permanently delete the tenant and associated records. Requests without explicit confirmation are rejected; deletion is blocked while a worker job is running.

## Business catalog
- POST /catalog/branches, GET /catalog/branches, PATCH /catalog/branches/{branch_id}
- POST /catalog/products, GET /catalog/products, PATCH /catalog/products/{product_id}
- Catalog records are tenant-scoped. Inactive records are excluded from list results unless include_inactive=true.

## Issues
- POST /issues — create an improvement action; every evidence ID must belong to the tenant.
- GET /issues
- PATCH /issues/{issue_id}

## QR
- Public QR submissions are limited to five requests per client IP and QR target per 60-second window; pseudonymous rate-limit buckets expire after 24 hours. Configure `CFI_RATE_LIMIT_SECRET` with a long random secret; production requests fail closed if it is missing.
- POST /qr/targets — create tenant-owned dynamic QR target.
- GET /qr/targets/{target_id}/image — render QR PNG.
- POST /public/qr/{token}/feedback — anonymous customer submission.
- QR rate limiting, printable PDF templates and survey customization remain incomplete.

## GPT Business Assistant
- POST /assistant/ask — read-only, bounded tenant evidence retrieval.
- Requires CFI_EXTERNAL_AI_ENABLED=true, OPENAI_API_KEY, and request body confirm_external_processing=true.
- Sends selected recent feedback text, issue fields, and latest analysis to OpenAI. No arbitrary SQL or write tools.

## CSV format
Required headers: `rating,text`. Supported optional columns: `external_id,branch_id,product_id,occurred_at`. Rating is 1–5. CSV supports UTF-8/UTF-8-BOM. XLSX reads the first worksheet and rejects formula cells, macros, duplicate/unsupported columns and oversized sheets. Raw row values are retained for provenance.

## Important limitations
API keys are a bootstrap auth mechanism, not a complete identity/RBAC platform. Official OAuth connectors, rate limiting, webhook signature verification, API key rotation UI, tenant-level consent/budgets, deletion audit retention, full observability and backup/restore drills remain required before production.
