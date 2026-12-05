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
