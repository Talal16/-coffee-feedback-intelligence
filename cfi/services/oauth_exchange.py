"""OAuth authorization-code to token exchange (PKCE). HTTPS only; errors carry codes only.

The client secret and the authorization code are sent in the request body and never
logged. Only access_token, refresh_token, expires_in and the granted scopes are returned.
"""
import httpx

TOKEN_URLS = {
    "google_business_profile": "https://oauth2.googleapis.com/token",
    "google_sheets": "https://oauth2.googleapis.com/token",
}
REVOKE_URLS = {
    "google_business_profile": "https://oauth2.googleapis.com/revoke",
    "google_sheets": "https://oauth2.googleapis.com/revoke",
}
MAX_CODE_LENGTH = 2048
MAX_SCOPE_FIELD = 4096


class TokenExchangeError(RuntimeError):
    """Short code only; never includes the code, secret, or response body."""


def exchange_code(provider: str, *, code: str, code_verifier: str, redirect_uri: str,
                  client_id: str, client_secret: str,
                  client: httpx.Client | None = None) -> dict:
    token_url = TOKEN_URLS.get(provider)
    if token_url is None:
        raise ValueError("unknown_provider")
    if not token_url.startswith("https://") or not redirect_uri.startswith("https://"):
        raise ValueError("https_required")
    if not code or len(code) > MAX_CODE_LENGTH:
        raise ValueError("invalid_code")
    if not 43 <= len(code_verifier) <= 128:
        raise ValueError("invalid_code_verifier")

    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        response = http.post(token_url, data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret,
        })
        if response.status_code != 200:
            raise TokenExchangeError(f"token_exchange_http_{response.status_code}")
        data = response.json()
        access = data.get("access_token")
        if not isinstance(access, str) or not access:
            raise TokenExchangeError("token_response_missing_access_token")
        result = {"access_token": access}
        if isinstance(data.get("refresh_token"), str):
            result["refresh_token"] = data["refresh_token"]
        if isinstance(data.get("expires_in"), int):
            result["expires_in"] = data["expires_in"]
        # Granular consent means the owner may grant fewer scopes than requested. Keep what the
        # provider says was granted so the caller can refuse an incomplete grant.
        scope = data.get("scope")
        if isinstance(scope, str) and len(scope) <= MAX_SCOPE_FIELD:
            result["granted_scopes"] = sorted({item for item in scope.split(" ") if item})
        return result
    finally:
        if owns:
            http.close()


def revoke_token(provider: str, token: str, client: httpx.Client | None = None) -> str:
    """Ask the provider to revoke a grant. Returns "revoked", "failed" or "unsupported".

    The token is sent in the form body only and never logged or echoed."""
    url = REVOKE_URLS.get(provider)
    if url is None or not token:
        return "unsupported"
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        response = http.post(url, data={"token": token})
        return "revoked" if response.status_code == 200 else "failed"
    except httpx.HTTPError:
        return "failed"
    finally:
        if owns:
            http.close()
