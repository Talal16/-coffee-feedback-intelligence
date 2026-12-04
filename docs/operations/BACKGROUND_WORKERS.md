# Background workers

CFI uses a database-backed queue for work that must survive API restarts. The current worker supports deterministic baseline analysis jobs.

## Local development

Apply migrations, then start the API and worker in separate terminals:

```bash
alembic upgrade head
uvicorn apps.api.main:app --reload
cfi-worker --poll-seconds 2
```

Queue a job with an authenticated request:

```bash
curl -X POST http://localhost:8000/api/v1/analysis/jobs \
  -H "Authorization: Bearer $CFI_TENANT_API_KEY"
```

The response contains a tenant-scoped `job_id`. Poll its status:

```bash
curl http://localhost:8000/api/v1/analysis/jobs/JOB_ID \
  -H "Authorization: Bearer $CFI_TENANT_API_KEY"
```

## Runtime behavior

- Jobs are persisted in PostgreSQL; Redis is not required for queue correctness.
- PostgreSQL row locks with `SKIP LOCKED` allow multiple workers to claim different jobs.
- Jobs have a 5-attempt limit, exponential retry delay, and a 5-minute lease.
- Expired running leases are returned to pending after worker crashes.
- Webhook deliveries have an 8-attempt limit and a 60-second lease. If a worker crashes, an expired lease is retried while attempts remain; an expired lease at the limit becomes terminally failed.
- Error details are redacted to exception class names; customer data and secrets are not written to job errors.
- Dedupe keys are unique per tenant. Re-requesting a completed/failed key requeues the same job record.
- Only deterministic baseline analysis is currently supported. External AI is not run by the worker.

## Completion and delivery semantics

Analysis result insertion and job acknowledgement are committed in the same database transaction. The completion update is conditional on the worker still owning the running lease; a worker that lost its lease cannot publish a stale result. A crash before commit leaves neither a completed job nor a committed analysis row, so the lease can be reclaimed and retried.

Outbound webhooks use **at-least-once** delivery. A receiver can accept an event immediately before the worker crashes or loses its lease, so the same event may be sent again. Receivers should deduplicate using the stable `X-CFI-Delivery` value; the retry attempt gets a new signature timestamp but retains the delivery ID and payload. Expired delivery leases are recovered up to the configured attempt limit, then marked failed for operator review.

This narrows the worker's duplicate-result window for database-backed analysis, but does not make every possible handler or external side effect exactly-once. Any future handler that performs external side effects must use a provider idempotency key or an outbox/inbox design.

Outbound webhook delivery is also at-least-once: a receiver can accept a request while the worker crashes before saving the acknowledgement, so a later lease recovery may send the same delivery again. Receivers must deduplicate using the stable `X-CFI-Delivery` ID. PR #20 adds disposable PostgreSQL tests for concurrent claims, expired-lease recovery, and terminal handling at the retry limit; these tests do not simulate a live external receiver or prove exactly-once delivery.

## Production operations

Docker Compose runs a one-shot migration service before the API and worker. For orchestrators, run `alembic upgrade head` as a release job before rolling out API/worker containers. Keep at least one worker replica running and alert on old pending jobs and terminal failures.


## Tenant deletion and job-claim locking

Tenant deletion selects all of the tenant's analysis jobs and **all** webhook deliveries using `SELECT ... FOR UPDATE` before checking for running work. Worker claims for both queues use PostgreSQL `FOR UPDATE SKIP LOCKED`. The PostgreSQL integration tests in `tests/test_postgres_tenant_deletion_races.py` exercise both transaction orderings for each queue:
- a worker claims first, so deletion waits and then observes the committed running/delivering state and rejects deletion with HTTP 409;
- deletion locks first, so the worker skips the locked job/delivery rather than claiming it.

The all-delivery lock is important: locking only rows already marked `delivering` left pending/retrying deliveries claimable during tenant deletion. The route now locks every tenant delivery before checking for active sends, preventing a new outbound send from starting concurrently with deletion.

These tests use only the CI-provisioned disposable `cfi_test` database. They cover analysis-job and outbound-webhook row locking, not every tenant-owned resource or all external side-effect failure modes.
