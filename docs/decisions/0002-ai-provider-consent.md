# ADR 0002: Explicit Consent for External AI

Status: Accepted.

AI features are disabled by default. External processing requires deployment-level enablement and explicit action-level confirmation. Gemini Flash analysis receives only quality-validated records and is bounded to 200 records per request. The GPT Business Assistant receives a bounded tenant-scoped evidence snapshot after per-request confirmation.

Rationale: avoid silent transfer of customer feedback to third-party model providers. Future per-tenant persisted consent, purpose-specific scopes, retention controls, usage budgets, and model routing must be implemented before broad production rollout. Keys stay in the customer's secret environment and are never returned to the UI.
