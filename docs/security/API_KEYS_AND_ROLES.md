# API Keys and Tenant Roles

## Managed API keys

- `POST /api/v1/api-keys` creates a key and returns its raw value exactly once.
- `GET /api/v1/api-keys` lists key metadata only; it never returns the key hash or raw secret.
- `DELETE /api/v1/api-keys/{key_id}` revokes a key.
- Create requests accept a name, role and optional expiry (1–3,650 days).
- A tenant can hold at most 50 active managed keys.
- Keys use a random `cfi_` token. Only its SHA-256 hash and short display prefix are stored.
- Authentication checks revocation and expiry, updates last-used time, and applies the tenant-wide API quota.

The currently configured `CFI_TENANT_API_KEYS` environment entries remain supported as bootstrap/emergency credentials and are treated as owner keys. They are not stored in the database and cannot be revoked through the API; rotate them in deployment configuration.

## Roles

| Role | Permissions |
| --- | --- |
| viewer | Read-only tenant API access |
| analyst | Read tenant data and create/update business records, feedback, orders and issues; cannot manage catalog, API keys, AI governance or webhooks |
| admin | Analyst permissions plus catalog, API key, AI governance and webhook administration; cannot permanently delete the tenant |
| owner | Full tenant administration, including permanent tenant data deletion and creating/revoking owner keys |

Role checks run in the shared authentication dependency, not only in the key-management routes. Reading or changing AI governance settings requires the admin role; these settings expose tenant consent and external-processing request budgets. Managed administrators cannot mint owner/admin credentials; only an owner can create those roles. An API key cannot revoke itself, avoiding accidental loss of the active credential during its own request.

This is API-key-level RBAC, not human user identity. User accounts, invitations, MFA, ownership transfer, per-user sessions and fine-grained custom permissions remain future work.
