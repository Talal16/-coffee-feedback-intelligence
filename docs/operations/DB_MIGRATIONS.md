# Database migrations

CFI uses Alembic for schema changes. Production startup deliberately does not call
SQLAlchemy `create_all`.

Before deploying a release:

1. Back up the tenant database and verify the restore procedure.
2. Run `alembic upgrade head` with the same `DATABASE_URL` as the API.
3. Deploy the API and workers.
4. Verify `GET /api/v1/health` and tenant-scoped smoke tests.

For a schema change, update SQLAlchemy models, generate a migration with
`alembic revision --autogenerate -m "describe change"`, inspect the generated
migration manually, and test both upgrade and downgrade against a disposable
database. Never run destructive migrations automatically on application startup.
