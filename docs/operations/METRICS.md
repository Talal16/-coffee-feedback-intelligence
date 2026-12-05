# Aggregate Metrics

The API exposes `GET /api/v1/metrics` in Prometheus text format only when `CFI_METRICS_ENABLED=true`. It is disabled by default and returns 404 otherwise.

Current aggregate metrics:
- `cfi_database_up`
- `cfi_analysis_jobs{status=...}`
- `cfi_webhook_deliveries{status=...}`

No tenant IDs, business content, customer data, endpoint URLs, or key identifiers are included. The readiness endpoint also reports aggregate analysis and webhook queue counts.

The metrics endpoint does not authenticate callers. Enable it only behind an ingress/network policy that permits access from trusted monitoring infrastructure; do not publish it directly to the internet. This is instrumentation, not a full alerting/observability stack: dashboards, latency/error histograms, worker heartbeats, tracing, log correlation and alert rules remain future work.

## Suggested alert thresholds (not configured)

These are starting points for owner review. No alert channel is configured in this repository.

- `cfi_database_up` is 0 or absent for 2 minutes: page the owner.
- `cfi_analysis_jobs{status="failed"}` increases by more than 10 in 1 hour: investigate.
- `cfi_webhook_deliveries{status="failed"}` increases by more than 25 in 1 hour: investigate the receiver.
- Backup freshness check exits 1: investigate.
