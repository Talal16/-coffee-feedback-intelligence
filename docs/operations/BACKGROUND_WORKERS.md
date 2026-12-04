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
- Error details are redacted to exception class names; customer data and secrets are not written to job errors.
- Dedupe keys are unique per tenant. Re-requesting a completed/failed key requeues the same job record.
- Only deterministic baseline analysis is currently supported. External AI is not run by the worker.

## Completion and delivery semantics

Analysis result insertion and job acknowledgement are committed in the same database transaction. The completion update is conditional on the worker still owning the running lease; a worker that lost its lease cannot publish a stale result. A crash before commit leaves neither a completed job nor a committed analysis row, so the lease can be reclaimed and retried.

This narrows the worker's duplicate-result window for database-backed analysis, but does not make every possible handler or external side effect exactly-once. Any future handler that performs external side effects must use a provider idempotency key or an outbox/inbox design.

## Production operations

Docker Compose runs a one-shot migration service before the API and worker. For orchestrators, run `alembic upgrade head` as a release job before rolling out API/worker containers. Keep at least one worker replica running and alert on old pending jobs and terminal failures.


## PostgreSQL integration coverage

The Python CI job provisions a disposable PostgreSQL 16 service and sets `CFI_TEST_POSTGRES_URL`. The integration module `tests/test_postgres_worker_concurrency.py` verifies:

- Two simultaneous worker sessions claim distinct pending jobs using PostgreSQL row locking and `SKIP LOCKED`.
- Expired leases are reclaimed by a new worker and the attempt counter increments.
- A stale lease owner cannot persist an analysis after reassignment; the current owner can complete it.

The tests skip explicitly when `CFI_TEST_POSTGRES_URL` is absent, so a developer's normal SQLite-only local run does not pretend to validate PostgreSQL locking. Latest CI run: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47346161026 (6/6 jobs passed; 66 backend tests passed, including 3 PostgreSQL integration tests).
