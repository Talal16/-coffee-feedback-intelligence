# Operations runbook (S04)

Owner-level switches are per tenant. Change them through the API, never by editing code:

- `GET /api/v1/settings/features` lists them; `PUT /api/v1/settings/features/{key}` with `{"enabled": true|false}` changes one (admin only, audited).
- `connectors_sync` (default off): when off, due connector syncs are skipped with reason `feature_disabled`.
- `monitoring_alerts` (default on): when off, `GET /api/v1/monitoring/summary` returns no alerts (counts stay visible).

## Security checks in CI (already running on every PR)
- Secrets: `secret-scan` (gitleaks; allowlist in `.gitleaksignore` and `.gitleaks.toml`). Blocking.
- Dependencies: `npm-audit-high` for dashboard and customer portal (blocking); `pip-audit` (report-only until triaged).
- Containers: `trivy-dockerfile` (report-only until triaged).
- Findings are triaged by recording a fix or an accepted risk in the PR and in `docs/HANDOVER.md`.

## Monitoring checks
1. `GET /api/v1/monitoring/summary` (admin): webhook deliveries, connectors and analysis jobs grouped by status, plus alerts.
2. Alerts to act on:
   - `webhook_deliveries_failed`: check the receiver URL, then retry via `POST /api/v1/webhooks/deliveries/{id}/retry`.
   - `connector_failed`: check `last_error_code` in `GET /api/v1/connectors`, then reconnect the source.
   - `analysis_jobs_failed`: check the job record, then re-run the analysis.

## Incident response
1. Stop the bleeding: turn off `connectors_sync` for the affected tenant; revoke any compromised API key via `/api/v1/api-keys`.
2. Record the time, the affected tenant and the first symptom in the audit trail.
3. Escalate to the platform owner (Talal Ibrahim) for anything touching tenant data, secrets or another tenant.
4. Never paste tokens, secrets, reviews or customer data into tickets or chat.

## Restore
1. Use the encrypted backup scripts in `scripts/` (see `docs/operations/` backup notes).
2. Verify the backup freshness before restoring.
3. Restore into a scratch database first; check tenant counts and the migration head.
4. Re-run `alembic upgrade head` and the smoke tests before pointing traffic back.

## Escalation
- Security or data exposure: stop sync, rotate keys, notify the owner through the approved channel. No external messages without human approval.
- Provider outage: leave the source `failed`; the scheduler retries after the interval.
