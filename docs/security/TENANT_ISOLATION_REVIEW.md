# Focused Tenant-Isolation Review

**Review date:** 2026-12-04  
**Review type:** Source-level API boundary review plus regression tests  
**Status:** Partial review; not an independent penetration test or production certification.

## Scope inspected

The review inspected the tenant principal and role gate in `cfi/api/dependencies.py`, tenant-owned API route modules for feedback/imports/jobs/catalog/orders/operations/governance/privacy/QR/audit/API keys/outbound webhooks, and the collection, analysis, quality, jobs, audit and outbound-webhook service boundaries.

Existing tenant tests were also inspected for feedback, catalog, orders/customers, privacy export/deletion, jobs, AI governance, QR catalog validation, issue evidence ownership, webhook endpoint management and audit events.

## Positive controls observed

- Authenticated API keys resolve to a single tenant principal; managed keys are hashed, expiry/revocation checked, and role gates are centralized.
- Resource lookups for jobs, issues, branches/products, customers, QR targets, webhook endpoints/deliveries and API keys include the authenticated tenant ID.
- Issue evidence IDs are checked against the same tenant before issue creation.
- Order creation validates branch, customer and product ownership against the authenticated tenant.
- QR target creation validates active branch/product ownership.
- Tenant export filters each included collection by tenant ID and omits raw API key material.
- Tenant deletion is owner-gated, explicitly confirmed, and checks for active analysis jobs and webhook deliveries.
- Assistant, deterministic analysis and quality processing query feedback/issues by tenant ID.
- Outbound webhook delivery re-loads the endpoint using both endpoint ID and delivery tenant ID; destination validation requires HTTPS and rejects non-global resolved IPs.

## Regression coverage added

`tests/test_tenant_isolation_idors.py` creates two tenants in one database and verifies that tenant B cannot use tenant A's identifiers to:
- update an issue;
- change a customer's consent;
- retrieve a QR image;
- list an endpoint's deliveries;
- requeue a webhook delivery;
- revoke an API key.

The test verifies the denied calls do not mutate tenant A's records, and that tenant A retains access to its own issue/customer/webhook data.

The dashboard was also reviewed for workspace switching. Previously, changing the API-key input left the previous tenant's in-memory feedback, insights, issues and catalog visible until a successful reconnect; in-flight requests could also repopulate stale state. PR #10 now clears tenant-scoped UI state immediately when the key changes, aborts the prior dashboard load, and ignores stale load/assistant/QR/export responses from an older key session.

## Findings and limits

No confirmed cross-tenant data disclosure or cross-tenant mutation was demonstrated in the inspected API paths. This statement is limited to the inspected code and tests; it is not a claim that all tenant isolation risks have been eliminated.

The review is not complete for:
- broader browser/dashboard authorization and cache isolation beyond the key-switch and stale-response handling added in PR #10;
- PostgreSQL row-level security or database-level composite tenant foreign keys;
- race conditions around tenant deletion versus newly claimed work;
- all worker crash/retry and webhook-delivery concurrency cases;
- production reverse-proxy trust and client-IP rate-limit configuration;
- DNS rebinding / time-of-check-to-time-of-use protection for outbound webhook destinations;
- external OAuth connectors, production infrastructure, secret rotation and live deployment settings.

SQLite API tests prove application-level filtering for these cases; they do not prove PostgreSQL locking behavior. PostgreSQL worker tests and backup/restore drill are covered separately by PRs #8 and #9.

## Release decision

Do not mark the tenant-isolation release gate complete based on this slice alone. Merge and run the new regression test, then continue with browser/cache review, database-level tenant constraints, worker/deletion race analysis, SSRF egress pinning and production configuration verification.


## CI validation and compatibility note

PR #10: https://github.com/Talal16/-coffee-feedback-intelligence/pull/10  
CI run: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47397502659

- All 6 CI jobs passed.
- Backend: 62 passed; Ruff passed.
- Dashboard, customer portal, SDK, Docker and Railway IaC checks passed.
- The first run on the unbounded dependency range selected FastAPI 0.165.1 and failed broadly inside FastAPI telemetry initialization with the resolved OpenTelemetry API. The project now constrains FastAPI to `>=0.115,<0.116`; rerun resolved FastAPI 0.115.14 and Starlette 0.46.2, and all backend tests passed.


## Dashboard key-switch mitigation

PR #10 also updates `apps/dashboard/src/App.tsx`:
- changing the API key immediately clears tenant-scoped in-memory data and tenant-specific UI results;
- the previous dashboard data load is aborted;
- load results are accepted only if they belong to the current key-session generation;
- assistant answers, QR image results and tenant exports are ignored if the key changes while those requests are in flight.

This reduces accidental cross-tenant display in a shared browser session. It does not replace separate browser profiles, server-side authorization, or a broader browser/cache security review.


## HTTP response caching follow-up (PR #17)

The dashboard requests tenant data from stable API URLs while the bearer key can change during workspace switching. API responses did not set a cache policy, so a browser's private HTTP cache could retain a response. RFC 9111 distinguishes private from shared caches and does not automatically prohibit private caching of authenticated responses. PR #17 adds `Cache-Control: no-store` centrally to `/api/v1/` responses. This addresses HTTP response caching at the API boundary; it does not inspect service workers, browser extensions, screenshots, devtools, or future client-side persistence. See [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html).

## Role-boundary follow-up (PR #16)

Reviewing the documented API-key role matrix against the shared authorization dependency found that `GET /api/v1/governance/ai` was not included in the admin-only read routes. Tenant isolation was intact, but a viewer or analyst could inspect the tenant's external-AI consent and request-budget settings despite AI governance being an admin capability in `API_KEYS_AND_ROLES.md`. PR #16 adds the centralized admin gate and managed-key regression coverage for viewer, analyst and admin. This follow-up does not complete the broader tenant-isolation review or certify all route/role combinations.


## Assistant validated-evidence boundary (PR #18)

The assistant now supplies only feedback rows with `quality_status="validated"` filtered by the authenticated tenant ID. A provider-mocked regression test checks that pending, quarantined, and foreign-tenant feedback is not included in the prompt, and that returned feedback text is treated as untrusted content. The assistant remains read-only; this focused test does not certify all prompt-injection or provider failure cases.
