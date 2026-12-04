# Deploy CFI on Railway

CFI ships a Railway Infrastructure-as-Code definition at `.railway/railway.ts`. It describes a complete small production stack: managed PostgreSQL, API, database-backed worker, dashboard and customer portal.

## Referral

Owner signup link: https://railway.com?referralCode=CSli_G

Railway's current published account docs state that a referred user receives $20 in Railway credits. This is subject to the live offer, account eligibility and Railway's terms. It is a credit balance, not a promise of free hosting or a hard spending cap. Check current plan and usage before provisioning. Railway allows one account per person; the business owner must sign up/sign in personally and complete any verification.

## Services

| Service | Source root | Process |
| --- | --- | --- |
| cfi-postgres | Railway-managed PostgreSQL | Persistent managed database |
| cfi-api | repository root | FastAPI; runs `alembic upgrade head` pre-deploy; readiness at `/api/v1/health/ready` |
| cfi-worker | repository root | `cfi-worker --poll-seconds 3` |
| cfi-dashboard | `apps/dashboard` | React/Vite build served by Nginx |
| cfi-customer-portal | `apps/customer-portal` | React/Vite build served by Nginx |

Redis is not needed. Both queues are database-backed. Keep PostgreSQL private; only the API, dashboard and customer portal need public HTTPS domains.

## Prerequisites

- Railway account owned by the business, authenticated by its owner.
- GitHub authorization so Railway can read `Talal16/-coffee-feedback-intelligence`.
- Node.js 22+, npm, and Railway CLI.
- Owner-approved Railway project/workspace and explicit approval for any resources that may incur charges.

Install CLI using Railway's official [CLI instructions](https://docs.railway.com/cli). Authenticate with `railway login` and verify with `railway whoami`.

## Plan and apply

From the repository root:

```bash
npm install
railway init --name coffee-feedback-intelligence
railway config plan
```

If an existing project should be used, link it explicitly instead of running `railway init`. Inspect the plan carefully. It should create the five services/resources above; stop if it proposes deleting or replacing any existing resource.

Apply the first reviewed plan to create the database and service resources. Do not generate public domains yet. The initial API can pass its unauthenticated readiness check while the owner configures its credentials.

After the services exist, provision the required variables securely in the Railway dashboard or CLI secret manager on both `cfi-api` and `cfi-worker`:

- `CFI_TENANT_API_KEYS`: a generated bootstrap credential in `tenant-id=secret` format.
- `CFI_RATE_LIMIT_SECRET`: at least 32 random bytes.
- `CFI_OUTBOUND_WEBHOOK_MASTER_KEY`: 64 hex characters (32 random bytes).
- `CFI_PUBLIC_BASE_URL`, `CFI_CUSTOMER_PORTAL_BASE_URL`, `CFI_CORS_ORIGINS`: fill after domains are generated.

Set the secrets on both `cfi-api` and `cfi-worker`. The IaC uses `preserve()` for these values, so plans do not overwrite or reveal them. `CFI_WEBHOOK_SECRETS`, `GEMINI_API_KEY` and `OPENAI_API_KEY` can remain empty. External AI is deliberately disabled by default.

The IaC uses `preserve()` for these values, so subsequent plans retain them without printing or overwriting them. Review the second plan and obtain owner approval before applying the updated service configuration:

```bash
railway config plan
railway config apply
```

The API pre-deploy step runs Alembic migrations. Wait for the API readiness check and worker deployment to succeed.

## Domains and runtime configuration

Generate Railway HTTPS domains for `cfi-api`, `cfi-dashboard` and `cfi-customer-portal`. Do not generate a public domain for PostgreSQL or the worker.

After domain creation, set these API service variables:

```dotenv
CFI_PUBLIC_BASE_URL=https://<api-domain>
CFI_CUSTOMER_PORTAL_BASE_URL=https://<customer-portal-domain>
CFI_CORS_ORIGINS=https://<dashboard-domain>,https://<customer-portal-domain>
```

Set `VITE_CFI_API_URL=https://<api-domain>/api/v1` on both frontend services. This is consumed as a Docker build argument, so redeploy both frontends after setting/changing it. Redeploy the API after updating its URLs/CORS settings.

## Smoke tests

- `https://<api-domain>/api/v1/health` returns liveness.
- `https://<api-domain>/api/v1/health/ready` reports database and queue readiness.
- Dashboard loads and reaches the API without CORS errors.
- Customer portal can submit a test QR rating.
- Worker processes an analysis job and an outbound webhook test.
- No PostgreSQL public endpoint exists.
- No secrets appear in logs or browser bundles.

Create a managed owner API key and securely deliver it to the business owner. Rotate the bootstrap key only after confirming the managed key works.

## Cost and backup controls

The $20 referral credit is not a usage cap. Check Railway's current plan, resource prices, metered usage and remaining credit before and after deployment. Stop before exceeding the owner's approved budget. Do not enable high availability, replicas, paid add-ons or external AI unless explicitly approved.

Configure encrypted off-site PostgreSQL backups and run a restore drill using [Backup/Restore](BACKUP_RESTORE.md). Railway hosting alone does not prove a tested recovery plan.

## Agent workflow

Follow [Railway Deployment Agent](../agents/RAILWAY_DEPLOYMENT_AGENT.md). The agent must hand off account creation/login and verification to the owner, inspect the infrastructure plan, obtain approval for billable changes, and verify every service before claiming success.
