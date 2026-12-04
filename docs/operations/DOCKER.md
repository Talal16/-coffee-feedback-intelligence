# Docker Compose (Development / Evaluation)

1. Copy `.env.example` to `.env`.
2. Set strong `POSTGRES_PASSWORD`, `CFI_TENANT_API_KEYS`, `CFI_RATE_LIMIT_SECRET`, and `CFI_OUTBOUND_WEBHOOK_MASTER_KEY`. Configure public API/dashboard/portal URLs and allowed origins.
3. Run: `docker compose -f deployment/docker/docker-compose.yml --env-file .env up --build`.
4. Dashboard: http://localhost:8080; customer portal: http://localhost:8081; API: http://localhost:8000/docs.

The stack uses PostgreSQL with a one-shot Alembic migration service before API and worker startup. The worker processes both analysis jobs and outbound webhook deliveries from the database-backed queues. Redis is not required by the current implementation.

Production startup does not call `create_all`; schema changes are applied by Alembic. Review [Database Migrations](DB_MIGRATIONS.md), [Backup/Restore](BACKUP_RESTORE.md), and [Outbound Webhooks](../integrations/OUTBOUND_WEBHOOKS.md) before deployment.

Do not expose database or internal service ports publicly. Put the API behind TLS termination and a firewall, restrict worker egress, use a secret manager, and configure encrypted off-site backups, monitoring and restore drills. Aggregate Prometheus metrics are disabled by default; set `CFI_METRICS_ENABLED=true` only when `/api/v1/metrics` is reachable exclusively by a trusted monitoring network.
