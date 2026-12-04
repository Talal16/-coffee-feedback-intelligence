# Outbound Webhooks

## Tenant API

- `POST /api/v1/webhooks/endpoints` creates an HTTPS destination and event subscription.
- `GET /api/v1/webhooks/endpoints` lists the current tenant's destinations. Signing secrets are never returned by list operations.
- `DELETE /api/v1/webhooks/endpoints/{endpoint_id}` disables a destination.
- `GET /api/v1/webhooks/endpoints/{endpoint_id}/deliveries` returns paginated delivery state.
- `POST /api/v1/webhooks/deliveries/{delivery_id}/retry` requeues a failed or retrying delivery.

A tenant can have up to 20 active endpoints. Event filters accept the currently supported audit action names or `*`. The endpoint creation response returns a signing secret once. It is derived from `CFI_OUTBOUND_WEBHOOK_MASTER_KEY`, tenant ID and endpoint ID; protect the master key and the returned secret. Production requires a random master key of at least 32 characters. Recreate an endpoint to rotate its derived signing secret.

## Event format and verification

The JSON body contains `id`, `type`, `created_at` and `data`. Headers include `X-CFI-Event`, `X-CFI-Delivery`, `X-CFI-Timestamp` and `X-CFI-Signature`. The signature is HMAC-SHA256 over the UTF-8 bytes of `timestamp + "." + raw_request_body`, using the endpoint signing secret. Compare signatures in constant time. Reject timestamps outside a short replay window and deduplicate on `X-CFI-Delivery` (or body `id`).

## Delivery semantics

Deliveries are persisted in the same database transaction as the originating audit event. The worker claims due records with leases, sends with a 10-second timeout and does not follow redirects. Non-2xx responses and transport errors retry with exponential backoff (2 seconds initially, capped at one hour), up to eight attempts. Operators can manually requeue failed or retrying deliveries. This is at-least-once delivery: receivers must be idempotent because a process can crash after the receiver accepts an event but before CFI records success.

## Destination security

Only HTTPS on port 443 is accepted. URL credentials, localhost, local/internal hostnames, and DNS answers containing non-public IP addresses are rejected at subscription time and rechecked before delivery. Redirects and ambient proxy environment variables are disabled. These checks are defense in depth, not a substitute for network egress controls: deploy workers behind an egress firewall that blocks private, link-local, metadata and control-plane networks. DNS rebinding/pinning and provider-specific endpoint allowlists remain production hardening work.

The master signing key is shared by API and worker processes. Never commit it to source control or expose it to the dashboard. Delivery history is tenant-scoped and included in privacy export/deletion.
