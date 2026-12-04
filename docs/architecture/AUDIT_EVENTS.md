# Tenant Audit Events

The API records append-only application audit events for branch/product creation and updates, issue creation and updates, customer creation and consent changes, order creation, and tenant AI governance changes. Events include the tenant, actor type (tenant API key), action, entity reference, limited metadata, and UTC timestamp.

Read the authenticated tenant's history with `GET /api/v1/audit/events`. Results are newest-first, paginated (maximum 100), and optionally filterable by exact action. There are no API mutation endpoints for audit events. Audit metadata intentionally avoids raw customer contact details and full order/customer payloads.

Audit rows are included in tenant privacy export and are deleted with the tenant's confirmed permanent data deletion. This is an application-level append-only history, not a cryptographically tamper-evident ledger or external compliance archive. User-level actor identity, immutable external retention, notifications, and broader event coverage remain future work.
