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
