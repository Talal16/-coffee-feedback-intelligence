# API Reference (Current Foundation)

Base path: `/api/v1`. Protected routes require `Authorization: Bearer <tenant-api-key>`. In a customer's deployment configure `CFI_TENANT_API_KEYS=tenant-id=long-random-secret`. Development-only fallback is `dev-tenant-key` when APP_ENV=development. Never use that key in production.

## Health & meta
- GET /health
- GET /

## Feedback
- POST /feedback — create one feedback record.
- GET /feedback?limit=50&offset=0 — tenant-scoped list.

## Collection / quality / analysis
- POST /collection/runs — register a source collection run; permission confirmation required. This currently registers a run; connector execution is not yet implemented.
- POST /imports/csv — authorized CSV import; multipart file, max 5 MB; requires permissions_verified=true.
- POST /quality/validate — validate pending feedback and quarantine invalid records.
- POST /analysis/run — deterministic baseline by default. Send `{"confirm_external_processing":true}` only when the tenant has authorized Gemini processing; deployment must also set `CFI_EXTERNAL_AI_ENABLED=true` and `GEMINI_API_KEY`. Only validated records (up to 200) are sent. Model is configured with `GEMINI_MODEL`.
- GET /insights/latest — latest tenant analysis result.

## Issues
- POST /issues
- GET /issues
- PATCH /issues/{issue_id}

## QR
- POST /qr/targets — create tenant-owned dynamic QR target.
- GET /qr/targets/{target_id}/image — render QR PNG.
- POST /public/qr/{token}/feedback — anonymous customer submission.
- QR PNG encodes the configured customer portal URL; configure CFI_CUSTOMER_PORTAL_BASE_URL before printing.

## GPT Business Assistant
- POST /assistant/ask — read-only, bounded tenant evidence retrieval.
- Requires CFI_EXTERNAL_AI_ENABLED=true, OPENAI_API_KEY, and request body `confirm_external_processing=true`.
- Sends selected recent feedback text, issue fields, and latest analysis to OpenAI. Do not enable without appropriate customer notice/consent. No arbitrary SQL or write tools.

## CSV format
Required header row; supported columns: `external_id,rating,text,branch_id,product_id,occurred_at`. Rating is 1–5. UTF-8/UTF-8-BOM supported. Raw row is retained for provenance.

## Important limitations
API keys are a bootstrap auth mechanism, not a complete identity/RBAC platform. Rate limiting, durable background jobs, webhook signature verification, schema migrations, API key rotation UI, and production-grade audit/observability are still planned. Do not expose the API publicly without those controls and a security review.
