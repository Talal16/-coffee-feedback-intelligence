# Implementation Status

This file records repository implementation status. A merged change and CI evidence do not certify production readiness or live provider access.

## Implemented on `main`

- Tenant API-key authentication with hashed managed keys, expiry/revocation, and viewer/analyst/admin/owner roles; authenticated and signed-webhook rate limits.
- FastAPI, SQLAlchemy, Alembic migrations, PostgreSQL-backed durable analysis jobs, worker leases/retries, readiness, and Docker/Railway IaC.
- Authorized CSV/XLSX imports, raw payload/provenance retention, source-ID deduplication, signed inbound webhooks, separate quality validation, and deterministic baseline analysis.
- Optional Gemini analysis and read-only OpenAI assistant with tenant AI opt-in, per-request confirmation, and request-count budgets.
- Tenant-scoped branches/products, pseudonymous customers, consent and orders, QR portal, evidence-linked issues/actions, audit events, outbound signed webhooks, export and confirmed deletion.
- React dashboard, Python SDK, backup/restore scripts, CI builds, and operational/security documentation.
- PRs #1, #2, #4, and #6–#12 are recorded as merged in `main`; see [HANDOVER.md](HANDOVER.md) for PR disposition and linked CI evidence.
- Disposable PostgreSQL backup/restore drill and PostgreSQL worker/concurrency coverage are recorded in the handover/issue history. These do not establish production backup controls or exactly-once external effects.

## Current review state

### PR #13 — tenant deletion / worker races

[PR #13](https://github.com/Talal16/-coffee-feedback-intelligence/pull/13) is open and unmerged. The change fixes the confirmed race where pending/retrying webhook deliveries could be claimed during tenant deletion, and adds PostgreSQL tests for both lock orderings of analysis jobs and webhook deliveries.

- Latest reported CI: [run 47436145873](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47436145873), 6/6 jobs passed. This handover correction commit reran the workflow; see the run for job-level test counts.
- The evidence is for that PR head. It is not evidence of a merged main change or production deletion recovery.
- Still needed: PR review/merge and green CI for the resulting main head.

### Sprint S02 — active P0 boundary and worker slices

- [PR #15](https://github.com/Talal16/-coffee-feedback-intelligence/pull/15) fixes bounded webhook crash recovery, fences stale-worker acknowledgements, redacts exception text, and documents at-least-once delivery. Latest CI passed 6/6 jobs; local backend suite passed 70 tests.
- [PR #16](https://github.com/Talal16/-coffee-feedback-intelligence/pull/16) requires admin for AI governance reads, aligning code with the role matrix. Viewer and analyst denials and admin access are covered; CI [run 47438097301](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47438097301) passed all 6 jobs.
- [PR #17](https://github.com/Talal16/-coffee-feedback-intelligence/pull/17) sets `Cache-Control: no-store` for API responses to reduce cross-workspace browser/intermediary cache reuse; CI [run 47438487613](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47438487613) passed all 6 jobs.
- [PR #18](https://github.com/Talal16/-coffee-feedback-intelligence/pull/18) filters the read-only assistant's feedback context to Quality-validated records. A mocked-provider regression test checks both validation state and tenant scope; full backend local suite passed 67 tests. CI [run 47439590952](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47439590952) passed all 6 jobs.
- PRs #15–#18 remain open and unmerged. Remaining S02 work includes the complete route/resource/role matrix, assistant context/citation review, PostgreSQL crash injection/receiver dedupe evidence, proxy trust and operational egress review.

## Remaining release gaps

### P0 — before real customer onboarding

- Complete a broader tenant isolation and IDOR review across API, database relationships, workers, webhooks, assistant, dashboard/browser and cache boundaries. Existing tests/reviews cover specific slices only.
- Extend worker failure/retry/idempotency review beyond current lease and deletion race coverage, including process-crash windows and future external side effects.
- Configure encrypted off-site backups, retention/scheduling and key recovery; perform and document an owner-approved production-like isolated restore drill. Existing disposable CI restore evidence is not production backup readiness.
- Add dependency, secret and container security scanning, triage findings, and document any explicitly accepted risks.
- Add actionable production monitoring, alerts and incident response procedures.
- Run a synthetic end-to-end import → quality → worker → analysis → dashboard release smoke flow.
- Review deletion recovery, retention, proxy trust, public endpoint abuse controls and production egress restrictions.

### P1 — core workflow completeness

- Human user identity, invitations, MFA, ownership transfer and custom fine-grained permissions.
- Async external AI, provider failover, token/currency usage metering, and validated assistant citations.
- QR survey customization, printable templates, accessibility and browser E2E coverage.
- Issue/action verification and measured improvement outcomes.
- POS-specific adapters, reconciliation and consent-aware downstream processing.

### P2 — integrations and scale

- Official OAuth connectors, provider-specific webhook adapters and resumable incremental cursors.
- Async SDK, Local Agent credential vault/scoped sync, Drive/Sheets and additional authorized sources.
- Complete Codex Business Owner setup: persist approved profile and workflow configuration, guide source consent/connector setup, and verify each setup step. The starter skill is documented in `.agents/skills/cfi-business-analyst/SKILL.md`; it is not a completed onboarding product.

## Deployment status

Railway IaC and local Docker workflows exist. No live Railway project, production deployment, paid resource provisioning, or customer-data import is recorded. Do not claim deployment or connector success without runtime evidence.

## Release gate

Do not deploy production or import real customer data until the current main head has passing CI; tenant isolation and worker failure/retry behavior have evidence-backed review; encrypted off-site backup/restore controls are verified; security scans are triaged; monitoring/incident response exists; and a synthetic end-to-end release flow passes. Require owner approval for paid resources, production changes, destructive actions and bulk imports.

## Project execution board

See the [Sprint Plan](demo/SPRINT_PLAN.md) and [HTML Sprint Board](demo/sprint-board.html). Update the canonical [`sprints.json`](demo/sprints.json) in the same PR as each sprint's implementation. A sprint becomes complete only after acceptance evidence is reviewable and its code is merged to the intended base branch.
