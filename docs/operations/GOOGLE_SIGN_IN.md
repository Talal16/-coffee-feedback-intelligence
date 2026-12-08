# Google sign-in: deployment and security notes

Dashboard users can sign in with Google (OpenID Connect). Only emails an admin has allow-listed for a workspace can sign in. API keys keep working unchanged.

## Required configuration (API service)

| Variable | Purpose |
| --- | --- |
| `CFI_GOOGLE_OIDC_CLIENT_ID` | OAuth client ID from Google Cloud (Web application). |
| `CFI_GOOGLE_OIDC_CLIENT_SECRET` | OAuth client secret. Keep it in the secret store, never in git. |
| `CFI_GOOGLE_OIDC_REDIRECT_URI` | Exactly `https://<api-host>/api/v1/auth/google/callback`. Register the same value in Google. |
| `CFI_SESSION_SECRET` | HMAC key for per-session CSRF tokens. Generate a random 32+ byte value. |
| `CFI_DASHBOARD_BASE_URL` | Dashboard origin, for example `https://<dashboard-host>`. Sign-in redirects here. |
| `CFI_CORS_ORIGINS` | Must include the dashboard origin. Credentials are allowed only for these origins. |
| `CFI_SESSION_TTL_HOURS` | Optional, default 8. |

Until all of the first four are set, `/api/v1/auth/google/*` returns 503.

## Same-site vs cross-site

The dashboard and API are usually on different hosts. On Railway, `*.up.railway.app` is on the Public Suffix List, so two such hosts are **different sites**. The session cookie is therefore `SameSite=None; Secure; HttpOnly`, which is sent on credentialed cross-site `fetch` calls over HTTPS.

Consequences:
- Browsers that block third-party cookies may refuse the session cookie. If sign-in appears to succeed but `/auth/session` returns 401, check the browser's cookie settings for the API host.
- If you control a custom domain, prefer serving the dashboard and API as subdomains of one registrable domain (for example `app.example.com` and `api.example.com`). Those are same-site, and the cookie can stay `SameSite=Lax`. This is the recommended production layout; the code does not need changing for it.

## How CSRF works

- The CSRF token is `HMAC(CFI_SESSION_SECRET, session_token)`. It is returned once in the JSON body of `GET /api/v1/auth/session`, never in a cookie.
- Every non-GET request authenticated by the session cookie must send `X-CSRF-Token` with that value. Otherwise the server returns 403.
- A cross-site page cannot read the JSON (CORS) and cannot add the custom header without a preflight, which is answered only for the configured dashboard origin.

## Sign-in rules

- The Google account's email must be verified, and the id_token must pass signature, audience, issuer, expiry, and nonce checks.
- Allow-list entries are per workspace. The same email may appear in more than one workspace without either admin learning about the other (adding an email returns the same response either way).
- If an email is allow-listed in **more than one active workspace**, sign-in fails closed (same redirect as an unknown email) until one entry is revoked. Recommended: one workspace per email per deployment.

## Known limits (this change)

- The dashboard's data screens still send the API key as a Bearer token. Using the session cookie for data calls is a follow-up.
- No refresh tokens are stored. A session ends at its expiry or on logout or revocation.
- MFA is delegated to the Google account.

## Invitations

Owners and admins create invitations under **Owner setup → Team invitations** (or `POST /api/v1/auth/invitations`).

- Each invitation is bound to **one email and one role** (`viewer`, `analyst`, or `admin`). Only the owner can invite or revoke an `admin`.
- The link is `<dashboard>/?invite=<token>`. It is shown **once**, at creation. Only the SHA-256 hash of the token is stored, so a database leak does not expose working links.
- Links expire (default 72 hours, at most 168) and are **single-use**. Acceptance consumes the link with a conditional update, so two concurrent accepts cannot both succeed.
- Revocation is immediate (`DELETE /api/v1/auth/invitations/{id}`). Pending invitations are listed with their status (pending, used, revoked, expired).
- Acceptance requires Google sign-in with the **verified** email the invitation was sent to. A mismatch fails and does **not** use up the link.
- Invalid, expired, revoked, used and mismatched links all return the same redirect (`?auth=failed`). Creating an invitation for someone who is already a member returns 409, which is visible only inside the inviter's own workspace.
- Every create, accept and revoke is written to the audit log. Tokens are never logged.

Invitations and Google sign-in share the workspace isolation rules above: an invitation is only visible to, and only revocable by, its own workspace.

## MFA

CFI does not implement its own multi-factor authentication. Two-step verification is handled by the Google account the user signs in with. CFI never sees, stores, or asks for passwords or one-time codes. Owners should enable two-step verification on the Google accounts they invite as admins.

## Operator checklist before enabling

1. Create the OAuth client and add the callback URL as an authorised redirect URI.
2. Set the required variables above. Set `CFI_SESSION_SECRET` from a secret store.
3. Confirm `CFI_CORS_ORIGINS` contains only the real dashboard origin.
4. Sign in once as the owner, then invite staff. Revoke any invitation you did not expect.
5. Choose the same-site or cross-site layout (see above), and test sign-in from the dashboard host.
