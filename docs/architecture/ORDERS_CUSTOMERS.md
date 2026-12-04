# Orders and pseudonymous customer identity

The tenant API accepts POS/order events at `POST /api/v1/orders` and optional pseudonymous customer references at `POST /api/v1/customers`. All list endpoints are tenant-filtered and paginated. External IDs are unique per tenant, so duplicate source deliveries return HTTP 409 rather than creating duplicate commercial records.

Customer records store an integration-owned `external_ref`, optional display name, optional one-way `contact_hash`, and explicit consent state (`unknown`, `granted`, or `withdrawn`). Raw phone numbers, email addresses, payment-card data, and payment credentials are not accepted or stored. Consent can be changed using `PATCH /api/v1/customers/{id}/consent`.

Orders include branch/customer references, status, currency, event time, and item snapshots. The server calculates line totals and order total using decimal arithmetic; it does not trust client-supplied totals. Branches, products, and customers must belong to the authenticated tenant; referenced catalog entries must be active.

This is an ingestion/API foundation, not a POS connector. Provider-specific authentication, cursor sync, refunds/adjustments semantics, and automated reconciliation remain provider-dependent. Consent state is recorded but no marketing or AI processing is automatically triggered by it.


## Database-enforced tenant relationships

The schema now uses composite foreign keys (tenant ID plus referenced object ID) for order-to-branch/customer, order-item-to-order/product, QR-target-to-branch/product and webhook-delivery-to-endpoint references. This supplements API validation so direct SQL writes cannot create these cross-tenant links. The migration checks existing rows first and fails closed if it finds orphaned or cross-tenant references.
