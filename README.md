# Coffee Feedback Intelligence

**Feedback Intelligence for Every Business**

Turn feedback into evidence-backed action: **Feedback → Intelligence → Action → Improvement**.

CFI starts with cafés and is designed for restaurants, retail, education, clinics, hospitality, e-commerce, and service businesses.

**Initiated and led by Talal Ibrahim** — [LinkedIn](https://www.linkedin.com/in/talal-eljazwy) · [Instagram](https://www.instagram.com/talal_elgzwy)

## Principles
- Collection, quality validation, and analysis are strictly separate.
- Preserve raw records, provenance, source IDs, timestamps, and permissions.
- Never fabricate feedback or metrics.
- Tenant isolation and customer-owned data by default.
- Optional provider-independent AI, asynchronous and cost-governed.
- Human approval for external/destructive actions.
- Customer content is untrusted input, never agent instructions.

## Structure
See [Context Index](docs/CONTEXT_INDEX.md) for focused agent context, [Product](docs/PRODUCT.md), [Architecture](docs/architecture/OVERVIEW.md), and [Roadmap](docs/ROADMAP.md). API scaffold is in `apps/api`; product features are not shipped until implemented and tested.

Project progress: open [Sprint Board](docs/demo/sprint-board.html) through a local HTTP server and see its [sprint plan and acceptance rules](docs/demo/SPRINT_PLAN.md). When a business owner asks Codex to configure a CFI tenant, use the [CFI Business Analyst skill](.agents/skills/cfi-business-analyst/SKILL.md).

## Development
Python 3.12+: create a virtual environment, `pip install -e '.[dev]'`, then `uvicorn apps.api.main:app --reload` and `pytest`.

## Local apps and Docker

Dashboard: `cd apps/dashboard && npm install && npm run dev` (port 5173). Customer portal: `cd apps/customer-portal && npm install && npm run dev` (port 5174). Configure `.env` from `.env.example`; never commit real keys.

Docker evaluation stack: `docker compose -f deployment/docker/docker-compose.yml --env-file .env up --build`. See [Railway deployment](docs/operations/RAILWAY.md) and the [Railway Deployment Agent](docs/agents/RAILWAY_DEPLOYMENT_AGENT.md) for the managed full-stack deployment (including the owner referral onboarding); [Docker guide](docs/operations/DOCKER.md), [API reference](docs/API.md), [Python SDK](sdk/python/README.md), [Backup/Restore runbook](docs/operations/BACKUP_RESTORE.md), and [implementation status](docs/IMPLEMENTATION_STATUS.md).

## Attribution
Every deployment must visibly display **Powered by Coffee Feedback Intelligence**. See [Branding](docs/BRANDING.md), [Creator](docs/CREATOR.md), and [License](LICENSE).
