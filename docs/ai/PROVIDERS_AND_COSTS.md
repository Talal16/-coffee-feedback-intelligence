# AI Providers & Cost Governance

Provider-independent adapter interface. Gemini Flash optional; OpenAI/others can be added. Core ingestion/dashboard must work with AI disabled. Tenant admin configures key in customer secret store and explicitly enables external data transfer. Keys never appear in frontend, prompts, logs, analytics, or Git.

Triggers: new validated batch, dataset change, scheduled refresh, manual request, dashboard freshness check. Dashboard only checks freshness and enqueues an idempotent background job; never call model on every refresh. Use dedupe keys, incremental windows, cache, concurrency limits, backoff, per-tenant budgets, kill switch, and usage reporting. Display last analysis, status, model/version, records covered, errors, tokens/cost where available.
## Owner choice in setup (7d)

The owner picks the provider in **Owner setup → Choose your AI provider** (`GET/PUT /api/v1/ai/choice`,
owner-only, audited as `ai.provider_chosen`). The service is `cfi/services/ai_choice.py`.

| Choice | Tier | What the owner must do |
|---|---|---|
| No external AI | free | nothing; the deterministic baseline runs inside CFI and no data leaves |
| Google Gemini (free tier) | free | read the AI warning (#76) and consent; it then connects directly |
| Claude (Anthropic), OpenAI | paid | consent **and** separately approve paid usage billed to their own provider account |

- Keys are never entered in the UI. A choice whose key is not set is saved as `waiting_for_key`, and the panel
  names the environment variable to add to the deployment secrets.
- The assistant refuses a paid provider without the paid approval (403), even if consent was given through the
  older `PUT /ai/consent`. Choosing "No external AI" withdraws both the consent and the paid approval.
- Choosing a provider marks the `ai_consent` setup step as done.
