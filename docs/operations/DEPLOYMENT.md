# Deployment: Railway First, Self-Hosted Supported

Railway is the preferred managed deployment target. The complete service topology and owner onboarding procedure are defined in [Railway Deployment](RAILWAY.md), with agent-specific safety and handoff rules in [Railway Deployment Agent](../agents/RAILWAY_DEPLOYMENT_AGENT.md).

The repository includes Railway IaC at `.railway/railway.ts` for:
- managed PostgreSQL;
- FastAPI service with Alembic pre-deploy migration and readiness health check;
- database-backed analysis/outbound-webhook worker;
- dashboard;
- customer portal.

Redis is not required. The queues are database-backed. PostgreSQL stays private; only the API and two frontend services receive public HTTPS domains.

The business owns its Railway account, workspace, project, credentials, billing and data. The owner must personally complete account signup/sign-in and verification. The supplied referral link is https://railway.com?referralCode=CSli_G; Railway's published account documentation currently states a $20 credit for referred users, subject to live eligibility and offer terms. Credits are not a usage cap or guarantee of free hosting.

Review the full Railway plan before applying. Human approval is required for provisioning, paid usage, plan upgrades, add-ons, domains/DNS, destructive changes and production deployment. Never expose database services or publish secrets. Keep external AI disabled unless separately approved.

Self-hosted Docker Compose remains supported. For either deployment model, follow [Database Migrations](DB_MIGRATIONS.md), [Backup/Restore](BACKUP_RESTORE.md), and [Metrics](METRICS.md). Document backup encryption, off-site retention, restore drills, health checks, secrets, rollback, sizing and monitoring. Never claim production readiness without verified recovery and operational checks.
