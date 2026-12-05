# Incident Runbook (API, Queue, Webhooks)

**Scope:** first response for the API, the analysis/webhook worker queue, and outbound webhook delivery. This runbook does not authorize production changes; any production action needs owner approval.

## Signals

Metrics come from `GET /api/v1/metrics`, which is enabled only when `CFI_METRICS_ENABLED=true` and returns aggregate counts with no tenant labels (see `docs/operations/METRICS.md`).

| Signal | Trigger for investigation | First check |
|---|---|---|
| `cfi_database_up` | Missing or 0 | Database reachability; `/api/v1/health/ready` returns 503 |
| `cfi_analysis_jobs{status="failed"}` | Rising since last hour | Last error field from `GET /api/v1/analysis/jobs/{id}` |
| `cfi_webhook_deliveries{status="failed"}` | Rising | Receiver status codes on the endpoint's deliveries list |
| Backup freshness (`scripts/check_backup_freshness.sh`) | Exit 1 | Whether backups are running and where they land |

Alert thresholds are not configured in this repository. They need an owner-approved alert channel.

## Triage steps

1. Confirm scope: one tenant or all tenants. Use tenant-scoped IDs only; never paste tenant data into a ticket.
2. Check readiness: `GET /api/v1/health/ready`.
3. Check jobs: look for repeated `last_error` values; do not retry blindly, because retries are capped per job.
4. Check webhooks: a receiver 5xx pattern means the receiver is failing, not CFI. Do not rotate endpoint secrets without owner approval.
5. Record the timeline, the affected tenant IDs, and the decision taken.

## Containment (needs owner approval)

- Disable one outbound endpoint: `DELETE /api/v1/webhooks/endpoints/{id}` (admin role; marks inactive).
- Revoke a leaked API key: `DELETE /api/v1/api-keys/{id}` (admin role).
- Suspend external AI: set `CFI_EXTERNAL_AI_ENABLED` off for the deployment.

## Restore

Follow `docs/operations/BACKUP_RESTORE.md`. Restore into a staging database first. Record the drill date, source checksum, duration, and data-loss window.

## Escalation

Escalate to the owner for: suspected cross-tenant exposure, a leaked secret, any production change, and any restore that replaces live data. Preserve logs and do not delete evidence.
