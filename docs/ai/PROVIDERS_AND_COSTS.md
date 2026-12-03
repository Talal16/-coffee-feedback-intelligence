# AI Providers & Cost Governance

Provider-independent adapter interface. Gemini Flash optional; OpenAI/others can be added. Core ingestion/dashboard must work with AI disabled. Tenant admin configures key in customer secret store and explicitly enables external data transfer. Keys never appear in frontend, prompts, logs, analytics, or Git.

Triggers: new validated batch, dataset change, scheduled refresh, manual request, dashboard freshness check. Dashboard only checks freshness and enqueues an idempotent background job; never call model on every refresh. Use dedupe keys, incremental windows, cache, concurrency limits, backoff, per-tenant budgets, kill switch, and usage reporting. Display last analysis, status, model/version, records covered, errors, tokens/cost where available.