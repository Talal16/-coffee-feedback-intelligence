# Connector Catalog & Delivery Status

Status meanings: **Implemented** = code exists and is covered by tests; **Planned** = architecture/backlog only; **Provider-dependent** = official access/scopes/account tier/exports required.

| Source | Approved method | Status | Notes |
|---|---|---|---|
| QR customer portal | CFI-generated token and API | Foundation implemented | Anonymous rating/text and dynamic target; per-IP rate limit is active; survey customization and PDF print templates remain |
| CSV | Owner upload | Implemented foundation | 5 MB and 10,000-row caps; UTF-8; explicit authorization; raw provenance |
| Branch catalog | Tenant-owned CFI API | Implemented | Create/list/update and active-state management |
| Product catalog | Tenant-owned CFI API | Implemented | Create/list/update and active-state management |
| Excel | Owner upload | Implemented foundation | XLSX first-sheet import; formulas/macros rejected; size, row and column caps |
| Generic inbound webhook | Tenant HMAC-SHA256 secret and signed JSON events | Implemented foundation | Timestamp replay window, payload/batch limits, tenant-wide rate limit and stable event ID deduplication; provider-specific adapters pending |
| Generic outbound webhook | Tenant-managed HTTPS endpoint subscriptions | Implemented foundation | Event filters, HMAC signatures, durable queue, bounded retries, delivery history and manual retry; receiver-specific adapters and egress firewall hardening pending |
| Python SDK | Installable synchronous package at sdk/python | Implemented foundation | Typed client methods for ingestion, analysis, customers/orders, issues/catalog and webhook management; async client and OAuth pending |
| POS / Orders | Official API, webhook, read-only DB/export | API foundation implemented; provider-dependent | Tenant-scoped order/customer ingestion and idempotent external IDs exist; provider credentials, cursors, adapters and reconciliation still required |
| Google Sheets / Drive | OAuth official APIs or explicit export | Planned | Explicit scopes and consent |
| Facebook / Instagram | Official Meta APIs | Provider-dependent | Eligible business account, permissions, app review where required |
| WhatsApp Business | Official Cloud API / approved provider webhook | Provider-dependent | No private inbox access without approved scope |
| Google Play reviews | Official API/export | Provider-dependent | Availability and permissions vary |
| Apple App Store reviews | Official API/export | Provider-dependent | Availability and permissions vary |
| CRM / Helpdesk / Email | Official APIs, webhooks, authorized mailbox | Planned | Avoid broad mailbox scopes |
| Website / In-app feedback | CFI SDK/API | Planned | Auth, idempotency, rate limits |
| Local files / databases | Explicit Local Agent selection | Planned | Read-only narrow paths; no home-directory scan |
| Google Maps | No scraper; only future official authorized method if allowed | Restricted | Do not read/reuse excluded uploaded Maps review exports |

No connector may bypass access controls, scrape private pages, evade rate limits, or expand beyond granted scopes. Collection, quality and analysis remain separate pipeline stages. Collection coverage and sync freshness must be shown honestly.
