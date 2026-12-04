# API Rate Limiting

Authenticated tenant API calls and signed inbound webhook deliveries share an atomic tenant-wide fixed-window limit. The default is 300 requests per tenant per 60 seconds; operators can change it with `CFI_API_RATE_LIMIT_PER_MINUTE`. The counter is shared across API keys belonging to the same tenant, so distributing traffic across keys does not bypass the quota. Requests beyond the limit receive HTTP 429 with a `Retry-After` header.

Anonymous QR feedback keeps its narrower per-IP/per-QR-target limit (five submissions per 60 seconds). Rate-limit bucket identifiers are HMAC-derived with `CFI_RATE_LIMIT_SECRET`; raw client IPs are not stored. Production must configure a high-entropy secret. Old buckets are pruned after 24 hours.

This is a basic abuse-control layer, not a full API gateway or DDoS defense. It does not provide per-route plans, IP reputation, bot detection, distributed edge filtering, or customer-specific fair-use analytics. The tenant-wide limit may need tuning for high-volume batch integrations.
