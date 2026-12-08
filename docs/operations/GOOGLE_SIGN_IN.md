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
