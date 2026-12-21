# Owner connection journey (Google Business Profile, Google Sheets; Facebook blocked)

Status 2026-12-21: implemented and tested with **test doubles only**. No live provider connection
has been made. Provider facts below were checked against official docs on 2026-12-21.

## What the owner sees
1. Integrations tab → each connector shows the exact scope requested, what Rafiq does with it
   (read-only list), the provider prerequisites, and what is missing on this deployment.
   No client id, client secret or technical setting is shown or asked for.
2. **Connect** → a one-time link on the CFI API (2 min, single use) sets an HttpOnly,
   SameSite=Lax binding cookie and forwards to the provider's own consent page.
3. Back on the dashboard with a short result code (`connected`, `authorization_denied`,
   `scope_not_granted`, `browser_mismatch`, …). Codes and state never reach the dashboard URL.
4. Google Business Profile only: **Choose locations** lists every location the grant reaches,
   with exclusions and reasons (not verified / no Voice of Merchant) and a `partial` flag when
   pagination limits were hit. The owner maps each location to a branch and ticks a confirmation
   per pair; shared names or proximity never map anything.
5. A separate tick authorizes review collection. Without it the scheduler skips GBP with
   `collection_not_authorized`. Reviews are fetched only for confirmed locations and tagged
   with the confirmed `branch_id`.
6. **Disconnect** asks the provider to revoke (Google `POST oauth2.googleapis.com/revoke`), then
   erases tokens, the pending transaction, location choices and collection consent even if the
   provider call fails; the owner is told which happened.

## Security contract (enforced in `cfi/services/connector_oauth.py`)
- Admin/owner role of the tenant only; staff, analyst and viewer refused (central gate and service).
  Cookie sessions need the CSRF header on every change (`cfi/api/dependencies.py`).
- Tenant comes from the principal or from a server-signed value, never from a query parameter.
- Transaction = signed state (tenant, provider, nonce, issued_at, 10 min TTL) + encrypted
  server record (PKCE verifier, nonce, initiator, browser-binding hash, redirect URI). Used once;
  cleared before the token exchange. A state from an older transaction is refused without
  touching the current one.
- Callback re-checks the initiator: the session or managed API key must still be live and admin.
- Granted scopes are checked against the provider's `scope` field (Google documents granular
  consent). Missing or unconfirmed → not connected, grant revoked, `scope_not_granted` /
  `scope_not_confirmed`.
- Client secrets are operator-side (`CFI_GBP_CLIENT_SECRET`, `CFI_GOOGLE_SHEETS_CLIENT_SECRET`).
  The legacy owner `PUT /config` secret path is refused when the operator holds the secret.
- `cfi/core/log_redaction.py` strips the query string of `/connectors/*/callback|begin` from
  uvicorn and httpx logs. Codes, tokens and raw callbacks are never logged or stored.
- PKCE S256 is sent. Google documents PKCE for installed apps, not explicitly for web-server
  apps; it is defence in depth here, never the only protection.

## Google Business Profile prerequisites (official docs)
- API access must be approved (GBP API contact form); quota 0 means not approved. CFI reports
  `gbp_api_access_not_approved` on 403/429 from discovery.
- Only scope: `business.manage` (broad). No read-only scope exists. CFI uses it for
  `accounts.list` (pageSize 20), `accounts.locations.list` (readMask, pageSize 100) and
  `reviews.list` only. Pages are bounded (5 account pages, 10 location pages, 20 review pages).
- Reviews only for verified locations; `metadata.hasVoiceOfMerchant` decides eligibility.
- Never scrape Google.

## Facebook / Instagram — blocked, not implemented
- Meta marks the Recommendation type (Page ratings) deprecated from Graph v22 (error 12), while
  the `/{page-id}/ratings` page shows no notice. Latest version v27.0. The existing adapter pins
  v25.0 and must be checked against a live Page before any use.
- Requirements: Page access token from a person with CREATE_CONTENT, MANAGE or MODERATE task,
  `pages_read_user_content`, Advanced Access with Business Verification / App Review.
- PKCE for manual Facebook Login exists only as an OIDC flow "still in testing": not relied on.
- A user token is not a Page token: Page tokens come from `/{user-id}/accounts` per Page.
- Decision: no Facebook login or Page selection until a Meta app with the permission, review
  status and a live ratings response are verified. Instagram professional comments are a
  separate data type (`instagram_manage_comments` / `instagram_business_manage_comments`).
  TikTok views and likes are not purchase evidence.

## Tests
`tests/test_owner_connection_journey.py` (22, test doubles), plus updated
`tests/test_connector_oauth_callback.py` and `tests/test_db_connector_config_exchange_scheduler.py`.
