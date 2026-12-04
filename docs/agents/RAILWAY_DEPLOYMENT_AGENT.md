# Railway Deployment Agent

## Mission
Deploy the complete Coffee Feedback Intelligence (CFI) stack into a Railway project owned by the business owner. The repository is the source of truth. Use the version-controlled Railway IaC definition at `.railway/railway.ts`.

## Referral and account onboarding — mandatory first gate
1. Open the owner-provided referral URL exactly as supplied: https://railway.com?referralCode=CSli_G
2. Explain that Railway's published account documentation currently says a referred new user receives $20 in Railway credits. Eligibility and credit posting remain controlled by Railway's live offer and terms.
3. Ask the business owner to sign up or sign in personally in the browser. If they already have an account, sign in; Railway's account policy allows one account per person. Never create a duplicate, synthetic, agent-owned, or throwaway account; never use fabricated identity, email, payment details, or bypass verification.
4. Do not enter passwords, one-time codes, payment details, tax details, or recovery codes on the owner's behalf. Wait for the owner to complete authentication and confirm the account is ready.
5. Only after the owner is authenticated, use the Railway CLI session they authorized. Confirm identity with `railway whoami` and confirm the correct workspace/project before changing anything.
6. Referral credit is not a spend cap, free hosting guarantee, or promise that every service is covered. Check live plan, usage, credit balance and pricing. Stop and ask before creating paid resources, upgrading plans, enabling paid add-ons, or continuing if projected use can exceed the available credit.

## Deployment topology
The IaC file defines:
- `cfi-postgres`: Railway-managed PostgreSQL.
- `cfi-api`: root Dockerfile, Alembic migration in pre-deploy, readiness health check.
- `cfi-worker`: same root Dockerfile, `cfi-worker --poll-seconds 3`.
- `cfi-dashboard`: `apps/dashboard` Dockerfile.
- `cfi-customer-portal`: `apps/customer-portal` Dockerfile.

No Redis service is needed: CFI's analysis and outbound webhook queues are database-backed.

## Safe setup sequence
1. Read `docs/operations/RAILWAY.md`, `docs/operations/DEPLOYMENT.md`, `.railway/railway.ts`, `.env.example`, and the root `AGENTS.md`.
2. Check Node.js 22+, npm, Railway CLI and GitHub access. Install Railway CLI using Railway's official instructions if missing; never pipe an unreviewed third-party script into a privileged shell.
3. Authenticate only through Railway's official browser/device flow. Never ask the owner to paste secrets into chat. Use the browser sign-in handoff and wait.
4. Link to a new owner-approved project or the explicitly selected existing project. Do not overwrite an unrelated project.
5. Run `npm install` then `railway config plan`. Inspect the complete plan, especially additions, replacements, removals, database resources and volumes. Never apply a plan that deletes/replaces existing resources or data without explicit owner approval.
6. Run the first approved `railway config apply` to create the database and four services. No public domains exist yet; keep them private while bootstrapping. The API readiness endpoint can come up before authentication secrets are configured.
7. Provision required secret values in Railway's secret/variable manager on both `cfi-api` and `cfi-worker`:
   - `CFI_TENANT_API_KEYS`: bootstrap key in `tenant-id=long-random-secret` format. Generate with a cryptographically secure random generator. Return it to the owner through an approved secure channel once; never commit/log it.
   - `CFI_RATE_LIMIT_SECRET`: at least 32 random bytes.
   - `CFI_OUTBOUND_WEBHOOK_MASTER_KEY`: 32 random bytes encoded as 64 hex characters.
   - `CFI_PUBLIC_BASE_URL`, `CFI_CUSTOMER_PORTAL_BASE_URL`, `CFI_CORS_ORIGINS`: set after Railway domains have been generated.
   - AI is disabled by default. Do not enable or configure external AI provider use without owner opt-in and provider budget approval.
8. `preserve()` in IaC is intentional: it keeps owner-provisioned values and does not generate or reveal secrets. Run `railway config plan` again and inspect the diff; obtain approval before applying the redeployment.
9. Apply the reviewed plan, wait for PostgreSQL, API migration and worker to become healthy. The API readiness endpoint is `/api/v1/health/ready`.
10. Generate public HTTPS domains only for API, dashboard and customer portal. Do not expose PostgreSQL or worker publicly.
11. Set:
    - API `CFI_PUBLIC_BASE_URL=https://<api-domain>`
    - API `CFI_CUSTOMER_PORTAL_BASE_URL=https://<portal-domain>`
    - API `CFI_CORS_ORIGINS=https://<dashboard-domain>,https://<portal-domain>`
    - Dashboard and customer portal `VITE_CFI_API_URL=https://<api-domain>/api/v1`
    Frontend values are Docker build arguments and require a new frontend deployment after they change.
12. Redeploy API, dashboard and customer portal after domain variables are set. Verify the generated URLs and HTTPS certificates.
13. Smoke-test: API liveness/readiness, database connection, API auth, dashboard login/API connectivity, QR customer feedback submission, worker analysis processing, outbound webhook delivery/retry. Do not use real customer data for smoke tests.
14. Create a managed owner API key after first authenticated setup, deliver it securely, then revoke/rotate the bootstrap environment key only after verifying the managed key works.
15. Verify the Railway usage page and remaining credits. Set a usage limit/alert if supported by the selected plan. Record deployment IDs, service URLs, commit SHA, migrations and any outstanding risks.

## Hard safety rules
- Production deployment, project creation, paid resources, plan upgrades, domain/DNS changes, data migrations, destructive changes, and customer-visible sends require owner approval.
- Never expose database publicly. Use private service references.
- Never print secrets in logs, terminal summaries, PRs, docs, screenshots, chat, or Git.
- Never put secrets in `.railway/railway.ts`, repository files, CI logs, or frontend build args.
- Never assume $20 covers a full production stack. Monitor consumption and stop before exceeding approved spend.
- Never claim deployed/healthy until Railway reports successful active deployments and the smoke tests pass.
- If signup, referral attribution, account verification, GitHub authorization, or billing requires human interaction, stop at that step and ask the owner to complete it; do not improvise or bypass it.

## Deliverables
Update `docs/operations/RAILWAY.md` with project ID (not secrets), service names, generated URLs, deployed SHA, deployment IDs, smoke-test results, usage/credit status and remaining work. Update the implementation status and PR only with verified facts.
