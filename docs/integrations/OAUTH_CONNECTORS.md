# OAuth Connectors: Owner Sign-In Flow

**Status:** Authorization URL, PKCE and tenant-bound state are implemented in `cfi/services/oauth_flow.py` with tests. **Not implemented:** callback token exchange, token storage, connector data collection, and any real provider. Each provider needs its own developer app and owner approval.

## Flow

1. During business setup, the Business Analyst asks the owner which platforms the business uses and whether CFI may connect and collect reviews through each platform's official API. The answer, scopes, and date go into the source plan (`docs/business-analyst/SOURCE_PLAN_TEMPLATE.md`).
2. An admin requests an authorization URL for an approved provider. CFI returns a URL with explicit scopes, a PKCE challenge, and a signed state bound to the tenant and provider, valid 10 minutes.
3. The owner signs in on the provider's own page. CFI never receives or stores the owner's password.
4. The provider redirects to CFI's callback. CFI verifies the state (signature, tenant, provider, expiry) before any exchange.
5. Token exchange and storage: **pending owner decision** (see below).

## Not allowed

- Scraping, headless-browser logins to a platform, or agent-driven sign-in on the owner's behalf.
- Scopes wider than the approved source plan.
- Excluded sources, including Google Maps review exports.

## Open decisions for the owner

1. **Token storage.** Storing OAuth refresh tokens needs encryption at rest. The repo has no encryption library today. Options: add the `cryptography` package (Fernet) with a new key setting such as `CFI_CONNECTOR_ENCRYPTION_KEY`, or defer storage until the first provider is chosen. This is a supply-chain and key-management change and needs approval.
2. **First provider.** Only after the owner has a developer app and approves its scopes.
3. **Platform list.** Which platforms the business actually uses. Connectors are built only for those.

## Token storage (approved by owner, implemented)

- Dependency: `cryptography` (Fernet), range `>=43,<52` in `pyproject.toml`.
- Key: `CFI_CONNECTOR_ENCRYPTION_KEY`, a Fernet key. Missing or invalid keys fail closed (`ConnectorKeyError`). Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and store it in the deployment secret store, never in Git.
- Storage: `connector_accounts` table (migration `0011_connector_accounts`), one row per tenant and provider, tokens stored only as Fernet ciphertext. Tokens are never returned by the API.
- Tests: `tests/test_connector_tokens.py` (round trip, no plaintext in ciphertext, fail-closed keys, tenant-scoped rows).

Still open: callback token exchange and the first real provider (needs the owner's developer app and approval of its scopes).

## Target: Multi-Source Connector Platform

The goal is a reusable connector platform, not a single Google or Meta integration. Each connector is added through the shared core, so the second and later connectors reuse the same design rather than repeating its mistakes.

| Phase | Scope | Result |
|---|---|---|
| A | Connector Platform Core | One model for adding and managing sources |
| B | Google Business Profile | First complete connector |
| C | Meta and WhatsApp | Social channel sources |
| D | Sheets/Drive and POS | Operational and order data |
| E | Owner Integration Center | Setup and management UI for every platform |
| F | Sync reliability | Realtime where offered, tuned polling otherwise |
| G | Security and release | Security review, E2E tests, controlled rollout |

**Before expanding connectors**, the existing P0 items must be complete: tenant isolation, operational backup and restore, security scanning and alerts, and a full E2E test.

**First connector: Google Business Profile.** Proceed only when the owner's account is eligible for the Business Profile API and the locations are verified. Until then, Phase A design work may proceed; no connector code, Google Cloud project, or OAuth client is created without owner approval.

## Deployment model

The platform is distributed as code that each owner or operator clones and runs as their own deployment:

- Each deployment has its own database, secrets (including `CFI_CONNECTOR_ENCRYPTION_KEY`), and provider developer apps. No shared credentials between deployments.
- Connectors are enabled per deployment through configuration. Nothing is hard-coded to one business, owner, or tenant.
- Operators can choose which platforms to enable and which scopes to request, within the same rules (official APIs only, no scraping, approved source plan).
- Each deployment is responsible for its own compliance with the platforms' terms and for the data it collects.

## Per-deployment eligibility gate

Eligibility is a deployment setting, not code. `cfi/services/connector_registry.py` decides which connectors are ready:

- `CFI_CONNECTORS_ENABLED`: comma-separated connector keys this deployment may use, for example `google_business_profile`. Empty by default.
- `CFI_GBP_CLIENT_ID`: the deployment's own Google OAuth client id. Its secret is never read by this gate.

A connector is ready only when it is enabled and its client id is set. Otherwise it is skipped with a reason code (`not_enabled_for_deployment` or `missing_client_id`) and the rest of the platform keeps working. The status view returns booleans and reason codes only, never secrets.

Scopes in `CONNECTOR_SPECS` are the proposed set and must still be approved by the owner before any deployment enables that connector. The authorization route and callback token exchange are not built yet.

## Connector platform state (Phase A core)

`cfi/services/connector_platform.py` holds provider-neutral state for each tenant and provider:

- New sources start `pending`. Only `record_verified_connection` sets `connected`, and it refuses unless the connector is enabled for the deployment and the connection was verified.
- `record_sync_result` records `last_sync_at` and `last_error_code`, and marks `failed` on errors.
- `revoke` sets `revoked`, records `revoked_at`, and replaces the stored tokens with an empty encrypted value.

Migration `0012_connector_sync_state` adds `last_sync_at` and `last_error_code`. It was verified up, down, and up on a scratch SQLite database.

Not built yet: the provider token exchange that produces the `verified` result, and any sync worker that calls a provider.
