# Deployment: Railway First, Self-Hosted Supported

Target services: API, dashboard, customer portal, worker, scheduler, PostgreSQL, Redis, object storage. Verify current Railway CLI, service/domain/volume/backup/pricing behavior before release; generated domains/custom TLS require explicit configuration and verification. Never assume free hosting or auto custom domains.

Provide Docker Compose and self-hosted instructions. Document migrations, health checks, backups/restore, secrets, sizing, logs, rollback. Customer owns Railway project and credentials. Affiliate link config via RAILWAY_AFFILIATE_URL; verify terms at signup and never promise retroactive attribution.