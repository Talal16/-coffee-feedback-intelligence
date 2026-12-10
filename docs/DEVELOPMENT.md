# Development

Requirements: Python 3.12+, Git. Optional Docker for PostgreSQL/Redis during future integration work.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn apps.api.main:app --reload
pytest
ruff check .
```

Copy .env.example to .env and use local-only credentials. Never commit .env. Begin each task with AGENTS.md and docs/CONTEXT_INDEX.md; read only the owning agent role and directly relevant architecture. Use synthetic fixtures only. Add tenant-boundary and failure-path tests with each data feature. Update docs and open a PR for review.

## Local apps

Dashboard: `cd apps/dashboard && npm install && npm run dev` (port 5173). Customer portal: `cd apps/customer-portal && npm install && npm run dev` (port 5174). Configure `.env` from `.env.example`; never commit real keys.

## Docker evaluation stack

`docker compose -f deployment/docker/docker-compose.yml --env-file .env up --build`. See [Docker guide](operations/DOCKER.md).
