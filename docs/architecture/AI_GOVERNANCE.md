# Tenant AI Governance

External AI calls require three independent gates:

1. The deployment operator enables external AI with `CFI_EXTERNAL_AI_ENABLED=true`.
2. The tenant explicitly enables processing through `PUT /api/v1/governance/ai`.
3. The individual AI operation supplies its existing per-request confirmation where supported.

Tenant settings are private to the authenticated tenant API key. New tenants default to disabled. The monthly request budget is tenant-configurable (0–10,000 requests) and resets on the first UTC day of each calendar month. A request is reserved before provider submission; provider errors still count because the external attempt may have been processed.

Read current state with `GET /api/v1/governance/ai`. Enable processing with:

```http
PUT /api/v1/governance/ai
Authorization: Bearer <tenant-api-key>
Content-Type: application/json

{"enabled": true, "monthly_request_limit": 100}
```

Disable immediately with `{"enabled": false, "monthly_request_limit": 100}`. A zero limit blocks all external requests. This is request-count governance, not a monetary/token cost ceiling; provider token usage and invoices are not yet metered. Tenant-level consent does not replace privacy notices, lawful basis, provider DPAs, or deployment administrator approval.
