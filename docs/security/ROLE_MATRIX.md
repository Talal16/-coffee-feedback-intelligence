# API Role Matrix

**Status:** Source-derived matrix for the current API. It records what the code enforces today; it is not an independent penetration test.
**Enforced by:** `cfi/api/dependencies.py::_authorize_request` (central gate, plus `get_tenant_principal`) and the route handlers listed below.
**Tested by:** `tests/test_role_matrix.py` (allowed vs. denied per role for representative routes), `tests/test_api_key_rbac.py`, `tests/test_tenant_isolation_idors.py`, `tests/test_tenant_isolation_idors_remaining.py`.

## Roles

Ranks: `viewer` 0 < `analyst` 1 < `admin` 2 < `owner` 3. Managed API keys carry one role. An unknown role gets rank -1 and is denied everywhere.

## Central gate rules

| Request | Minimum role | Paths |
|---|---|---|
| Any `GET`/`HEAD`/`OPTIONS` | viewer | Default for tenant data |
| `GET` | admin | `/api/v1/privacy/export`, `/api/v1/api-keys*`, `/api/v1/governance/ai*`, `/api/v1/webhooks/endpoints*`, `/api/v1/connectors*` |
| Any write (`POST`/`PUT`/`PATCH`/`DELETE`) | analyst | Default for tenant writes |
| Any write | admin | `/api/v1/api-keys*`, `/api/v1/governance/ai*`, `/api/v1/webhooks/endpoints*`, `/api/v1/webhooks/deliveries*`, `/api/v1/connectors*`, and `/api/v1/catalog` writes |
| `DELETE /api/v1/privacy/data` | owner | Tenant deletion |

## Route matrix (tenant principal required)

Prefix `/api/v1`. "V" = viewer, "A" = analyst, "M" = admin, "O" = owner. A cell gives the lowest role allowed.

| Route | Method | Minimum role | Notes |
|---|---|---|---|
| `/feedback` | GET | V | |
| `/feedback` | POST | A | Idempotent by source ID |
| `/imports/csv`, `/imports/xlsx` | POST | A | Explicit permission confirmation required |
| `/analysis/jobs` | POST | A | |
| `/analysis/jobs/{job_id}` | GET | V | Tenant-scoped lookup |
| `/collection/runs`, `/quality/validate`, `/analysis/run` | POST | A | |
| `/insights/latest` | GET | V | |
| `/issues` | GET | V | |
| `/issues` | POST | A | Evidence IDs checked against tenant |
| `/issues/{issue_id}` | PATCH | A | Foreign ID returns 404 |
| `/catalog/branches`, `/catalog/products` | GET | V | |
| `/catalog/branches`, `/catalog/products`, `/catalog/*/{id}` | POST, PATCH | M | Catalog writes are admin-only |
| `/customers` | GET | V | |
| `/customers` | POST | A | |
| `/customers/{customer_id}/consent` | PATCH | A | Foreign ID returns 404 |
| `/orders` | GET | V | |
| `/orders` | POST | A | Branch, customer and product must belong to tenant |
| `/qr/targets` | POST | A | Branch and product must be active and owned by tenant |
| `/qr/targets/{target_id}/image` | GET | V | Foreign ID returns 404 |
| `/assistant/ask` | POST | A | Validated feedback only; external AI needs confirmation and deployment opt-in |
| `/governance/ai` | GET | M | |
| `/governance/ai` | PUT | M | |
| `/api-keys` | GET | M | Never returns key material |
| `/api-keys` | POST | M | Admin cannot mint owner or admin keys |
| `/api-keys/{key_id}` | DELETE | M | Only owner may revoke an owner key |
| `/webhooks/endpoints` | GET, POST | M | Secret shown once on create |
| `/webhooks/endpoints/{endpoint_id}` | DELETE | M | Foreign ID returns 404 |
| `/webhooks/endpoints/{endpoint_id}/deliveries` | GET | M | Foreign ID returns 404 |
| `/webhooks/deliveries/{delivery_id}/retry` | POST | M | Foreign ID returns 404 |
| `/privacy/export` | GET | M | Raw API key material omitted |
| `/privacy/data` | DELETE | O | Explicit confirmation; blocked while jobs or deliveries are active |
| `/audit/events` | GET | V | Tenant-scoped |
| `/competitors`, `/competitors/research-brief`, `/competitors/{id}/items` | GET | V | Tenant-scoped |
| `/competitors/comparison`, `/competitors/actions` | GET | V | Computed, creates nothing |
| `/competitors/suggestions` | POST | A | Stores suggestions only |
| `/competitors/actions` | POST | A | Creates proposed issues; the owner approves |
| `/competitors`, `/competitors/{id}/decision`, `/competitors/{id}/sources` | POST | O | Add, confirm or reject, approve a page |
| `/competitors/import`, `/competitors/{id}/notes`, `/competitors/{id}/sources/{id}/collect` | POST | M | Confirmed competitors only |

## Routes without a tenant principal

These are reachable without a managed API key. Their protection is something other than a role.

| Route | Protection |
|---|---|
| `GET /api/v1/health`, `/api/v1/health/ready`, `/api/v1/metrics` | Health and metrics only; no tenant data. Metrics is excluded from the OpenAPI schema. |
| `POST /api/v1/public/qr/{token}/feedback` | Token possession plus public rate limit |
| `POST /api/v1/webhooks/{tenant_id}/{source}` | Per-tenant HMAC-SHA256 signature, timestamp window, payload size limit. Unknown tenant returns 404 |

## Known gaps (not closed by this document)

- The role matrix is enforced by path prefix in the central gate. A new route under a prefix inherits that rule automatically, but a route outside the listed prefixes defaults to analyst for writes and viewer for reads. Review new admin-sensitive routes against this table.
- Role checks do not replace the tenant-scoped query checks; both apply.
- Browser/dashboard authorization, PostgreSQL row-level security, and proxy trust are not covered here. See `docs/security/TENANT_ISOLATION_REVIEW.md`.

## Owner integration centre (added with the connector screen)

| Route | Method | Minimum role | Notes |
|---|---|---|---|
| `/connectors` | GET | M | Lists connectors, settings and connection state. Never returns client secrets or tokens. |
| `/connectors/{provider}/config` | PUT | M | Sets enabled, client ID, encrypted client secret, and settings. Audited without secret or client ID values. |

Tested by `tests/test_role_matrix.py` (viewer and analyst denied) and `tests/test_connectors_api.py`.

