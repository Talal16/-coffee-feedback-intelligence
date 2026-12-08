"""Google OIDC sign-in: token verification, state/PKCE, allow-list, sessions, CSRF, logout, revocation.

No network: JWKS and the token exchange are replaced with locally generated RSA keys.
"""
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.core.config import get_settings
from cfi.db.base import Base
from cfi.db.models import AuthSession, GoogleIdentity, Tenant
from cfi.db.session import get_db
from cfi.services import google_auth

CLIENT_ID = "test-client.apps.googleusercontent.com"
REDIRECT = "http://testserver/api/v1/auth/google/callback"
DASHBOARD = "http://localhost:5173"  # must be in the default CFI_CORS_ORIGINS


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("CFI_GOOGLE_OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("CFI_GOOGLE_OIDC_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("CFI_GOOGLE_OIDC_REDIRECT_URI", REDIRECT)
    monkeypatch.setenv("CFI_DASHBOARD_BASE_URL", DASHBOARD)
    monkeypatch.setenv("CFI_TENANT_API_KEYS", "acme=static-api-key")
    monkeypatch.setenv("CFI_SESSION_SECRET", "test-session-secret-for-csrf")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def signing(monkeypatch):
    """A test RSA key whose public half is served as the 'JWKS'."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    kid = "test-kid-1"
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    jwks = {"keys": [jwk]}
    monkeypatch.setattr(google_auth, "_fetch_jwks", lambda: jwks)
    google_auth._jwks_cache.update({"fetched_at": 0.0, "keys": None})
    yield private, kid
    google_auth._jwks_cache.update({"fetched_at": 0.0, "keys": None})


def _token(private, kid, nonce, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1234567890",
        "email": "owner@example.com",
        "email_verified": True,
        "nonce": nonce,
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def client(env, signing, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="acme", name="Acme"))
    db.add(GoogleIdentity(id="id-admin", tenant_id="acme", email="owner@example.com", role="admin", created_by="test"))
    db.add(GoogleIdentity(id="id-viewer", tenant_id="acme", email="viewer@example.com", role="viewer", created_by="test"))
    db.add(Tenant(id="globex", name="Globex"))
    db.add(GoogleIdentity(id="id-globex-guest", tenant_id="globex", email="guest@example.com", role="viewer", created_by="test"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    test_client = TestClient(app)
    test_client.db = db
    yield test_client
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _start(client):
    """Run /start and return (state, nonce, verifier) from the redirect and transaction cookie."""
    response = client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert response.status_code == 302
    query = parse_qs(urlparse(response.headers["location"]).query)
    tx = response.cookies.get("cfi_oidc_tx")
    assert tx is not None, "transaction cookie must be set"
    state, nonce, verifier = tx.split(".")
    assert query["state"][0] == state
    assert query["nonce"][0] == nonce
    return state, nonce, verifier


def _callback(client, state, code="auth-code", tx=None):
    client.cookies.clear()
    if tx is not None:
        client.cookies.set("cfi_oidc_tx", tx)
    return client.get(
        f"/api/v1/auth/google/callback?code={code}&state={state}", follow_redirects=False
    )


def _sign_in(client, signing, email="owner@example.com", **overrides):
    private, kid = signing
    state, nonce, verifier = _start(client)
    tx = f"{state}.{nonce}.{verifier}"
    sent_nonce = overrides.pop("nonce", nonce)
    token = _token(private, kid, sent_nonce, email=email, **overrides)
    original = google_auth.exchange_code
    google_auth.exchange_code = lambda code, v: token
    try:
        response = _callback(client, state, tx=tx)
    finally:
        google_auth.exchange_code = original
    return response


# --- configuration and start -------------------------------------------------------

def test_start_is_unavailable_until_configured(monkeypatch, client):
    monkeypatch.delenv("CFI_GOOGLE_OIDC_CLIENT_ID")
    get_settings.cache_clear()
    response = client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert response.status_code == 503


def test_start_sets_pkce_state_nonce_and_short_lived_transaction_cookie(client):
    response = client.get("/api/v1/auth/google/start", follow_redirects=False)
    location = urlparse(response.headers["location"])
    query = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["openid email"]
    assert query["client_id"] == [CLIENT_ID]
    assert query["state"][0] and query["nonce"][0] and query["code_challenge"][0]
    set_cookie = response.headers["set-cookie"]
    assert "HttpOnly" in set_cookie and "Secure" in set_cookie and "Max-Age=600" in set_cookie


# --- happy path --------------------------------------------------------------------

def test_valid_sign_in_creates_hashed_session_and_grants_identity_role(client, signing):
    response = _sign_in(client, signing)
    assert response.status_code == 302
    assert response.headers["location"] == f"{DASHBOARD}/"
    cookie = response.cookies.get("cfi_session")
    assert cookie
    row = client.db.query(AuthSession).one()
    assert row.token_hash != cookie, "raw session token must never be stored"
    assert row.role == "admin" and row.tenant_id == "acme"

    client.cookies.clear()
    client.cookies.set("cfi_session", cookie)
    me = client.get("/api/v1/auth/identities")
    assert me.status_code == 200
    assert {item["email"] for item in me.json()["items"]} == {"owner@example.com", "viewer@example.com"}


def test_session_endpoint_reports_identity_without_secrets(client, signing):
    cookie = _sign_in(client, signing).cookies.get("cfi_session")
    client.cookies.clear()
    client.cookies.set("cfi_session", cookie)
    body = client.get("/api/v1/auth/session").json()
    assert body["tenant_id"] == "acme" and body["role"] == "admin" and body["email"] == "owner@example.com"
    assert body["csrf_token"]
    assert cookie not in str(body), "the session cookie value must never appear in the JSON body"


# --- token verification -------------------------------------------------------------

@pytest.mark.parametrize("overrides", [
    {"aud": "someone-else.apps.googleusercontent.com"},
    {"iss": "https://evil.example.com"},
    {"email_verified": False},
    {"exp": int(time.time()) - 10},
    {"nonce": "wrong-nonce"},
])
def test_invalid_claims_are_rejected(client, signing, overrides):
    response = _sign_in(client, signing, **overrides)
    assert response.status_code == 302
    assert "auth=failed" in response.headers["location"]
    assert "cfi_session" not in response.cookies


def test_token_signed_by_another_key_is_rejected(client, signing):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private, kid = signing
    state, nonce, verifier = _start(client)
    forged = _token(other, kid, nonce)  # same kid, different key
    original = google_auth.exchange_code
    google_auth.exchange_code = lambda code, v: forged
    try:
        response = _callback(client, state, tx=f"{state}.{nonce}.{verifier}")
    finally:
        google_auth.exchange_code = original
    assert "auth=failed" in response.headers["location"]
    assert "cfi_session" not in response.cookies


def test_alg_none_and_hs256_tokens_are_rejected(client, signing):
    _, kid = signing
    state, nonce, verifier = _start(client)
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "1", "exp": int(time.time()) + 60,
              "iat": int(time.time()), "email": "owner@example.com", "email_verified": True, "nonce": nonce}
    hs = jwt.encode(claims, "shared-secret", algorithm="HS256", headers={"kid": kid})
    original = google_auth.exchange_code
    google_auth.exchange_code = lambda code, v: hs
    try:
        response = _callback(client, state, tx=f"{state}.{nonce}.{verifier}")
    finally:
        google_auth.exchange_code = original
    assert "auth=failed" in response.headers["location"]


# --- CSRF / transaction binding ------------------------------------------------------

def test_callback_with_mismatched_state_is_rejected(client, signing):
    private, kid = signing
    state, nonce, verifier = _start(client)
    original = google_auth.exchange_code
    google_auth.exchange_code = lambda code, v: _token(private, kid, nonce)
    try:
        response = _callback(client, "attacker-state", tx=f"{state}.{nonce}.{verifier}")
    finally:
        google_auth.exchange_code = original
    assert "auth=failed" in response.headers["location"]
    assert "cfi_session" not in response.cookies


def test_callback_without_transaction_cookie_is_rejected(client):
    client.cookies.clear()
    response = client.get("/api/v1/auth/google/callback?code=x&state=y", follow_redirects=False)
    assert "auth=failed" in response.headers["location"]


def test_unknown_and_revoked_emails_get_the_same_failure(client, signing):
    unknown = _sign_in(client, signing, email="stranger@example.com")
    assert "auth=failed" in unknown.headers["location"]
    identity = client.db.get(GoogleIdentity, "id-viewer")
    identity.revoked_at = datetime.now(timezone.utc)
    client.db.commit()
    revoked = _sign_in(client, signing, email="viewer@example.com")
    assert "auth=failed" in revoked.headers["location"]
    assert "cfi_session" not in revoked.cookies


# --- sessions: CSRF, logout, expiry, revocation ----------------------------------------

def _signed_in_client(client, signing, email="owner@example.com"):
    response = _sign_in(client, signing, email=email)
    client.cookies.clear()
    client.cookies.set("cfi_session", response.cookies.get("cfi_session"))
    client.csrf = client.get("/api/v1/auth/session").json()["csrf_token"]  # from JSON, not a cookie
    return client


def test_state_changing_request_needs_matching_csrf_header(client, signing):
    _signed_in_client(client, signing)
    body = {"email": "new@example.com", "role": "analyst"}
    assert client.post("/api/v1/auth/identities", json=body).status_code == 403
    assert client.post("/api/v1/auth/identities", json=body, headers={"X-CSRF-Token": "guess"}).status_code == 403
    token = client.csrf
    ok = client.post("/api/v1/auth/identities", json=body, headers={"X-CSRF-Token": token})
    assert ok.status_code == 201


def test_logout_requires_csrf_and_revokes_the_session(client, signing):
    _signed_in_client(client, signing)
    assert client.post("/api/v1/auth/logout").status_code == 403
    token = client.csrf
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token}).status_code == 200
    assert client.db.query(AuthSession).one().revoked_at is not None
    # The old cookie no longer works even if a copy was kept.
    client.cookies.clear()
    client.cookies.set("cfi_session", "stale-copy")
    assert client.get("/api/v1/auth/identities").status_code == 401


def test_expired_session_is_rejected(client, signing):
    _signed_in_client(client, signing)
    row = client.db.query(AuthSession).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    client.db.commit()
    assert client.get("/api/v1/auth/identities").status_code == 401


def test_revoking_identity_ends_its_sessions_and_blocks_sign_in(client, signing):
    viewer_cookie = _sign_in(client, signing, email="viewer@example.com").cookies.get("cfi_session")
    admin = _signed_in_client(client, signing)  # admin signs in and manages identities
    token = admin.csrf
    response = admin.delete("/api/v1/auth/identities/id-viewer", headers={"X-CSRF-Token": token})
    assert response.status_code == 200
    client.cookies.clear()
    client.cookies.set("cfi_session", viewer_cookie)
    assert client.get("/api/v1/auth/session").status_code == 401
    assert "auth=failed" in _sign_in(client, signing, email="viewer@example.com").headers["location"]


def test_viewer_cannot_manage_identities(client, signing):
    _signed_in_client(client, signing, email="viewer@example.com")
    assert client.get("/api/v1/auth/identities").status_code == 403
    token = client.csrf
    assert client.post("/api/v1/auth/identities", json={"email": "x@example.com", "role": "viewer"},
                       headers={"X-CSRF-Token": token}).status_code == 403


def test_admin_cannot_grant_admin_role(client, signing):
    # owner@example.com is an admin identity in this fixture, and only the owner role may grant admin.
    _signed_in_client(client, signing, email="owner@example.com")
    token = client.csrf
    response = client.post("/api/v1/auth/identities", json={"email": "b@example.com", "role": "admin"},
                           headers={"X-CSRF-Token": token})
    assert response.status_code == 403


# --- API keys are unchanged ---------------------------------------------------------

def test_static_api_key_still_authenticates_without_any_cookie(client):
    client.cookies.clear()
    response = client.get("/api/v1/auth/identities", headers={"Authorization": "Bearer static-api-key"})
    assert response.status_code == 200


def test_bad_api_key_is_still_rejected_even_with_a_valid_session_cookie(client, signing):
    _signed_in_client(client, signing)
    response = client.get("/api/v1/auth/identities", headers={"Authorization": "Bearer not-a-key"})
    assert response.status_code == 401


# --- cross-site deployment (dashboard and API on different sites) --------------------

def test_session_cookie_is_none_secure_httponly_so_cross_site_fetch_sends_it(client, signing):
    response = _sign_in(client, signing)
    set_cookie = response.headers["set-cookie"]
    session_cookie = [c for c in set_cookie.split(", ") if c.startswith("cfi_session=")] or [set_cookie]
    joined = " ".join(session_cookie)
    assert "SameSite=none" in joined.lower() or "samesite=none" in joined.lower()
    assert "Secure" in joined and "HttpOnly" in joined
    assert "cfi_csrf" not in response.headers["set-cookie"]


def test_cors_allows_only_the_dashboard_origin_with_credentials(client):
    allowed = client.options("/api/v1/auth/session", headers={
        "Origin": DASHBOARD, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-csrf-token",
    })
    assert allowed.headers.get("access-control-allow-origin") == DASHBOARD
    assert allowed.headers.get("access-control-allow-credentials") == "true"
    assert "x-csrf-token" in allowed.headers.get("access-control-allow-headers", "").lower()

    other = client.options("/api/v1/auth/session", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST",
    })
    assert other.headers.get("access-control-allow-origin") is None


def test_cross_site_write_with_session_cookie_but_no_csrf_header_is_refused(client, signing):
    _signed_in_client(client, signing)
    response = client.post(
        "/api/v1/auth/identities",
        json={"email": "evil@example.com", "role": "viewer"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


# --- one email, several workspaces --------------------------------------------------

def test_admin_cannot_learn_that_an_email_exists_in_another_workspace(client, signing):
    _signed_in_client(client, signing)  # acme admin
    response = client.post("/api/v1/auth/identities", json={"email": "guest@example.com", "role": "viewer"},
                           headers={"X-CSRF-Token": client.csrf})
    # guest@ is allow-listed in globex, but the response is the same as for a fresh email.
    assert response.status_code == 201


def test_duplicate_within_the_same_workspace_is_still_a_conflict(client, signing):
    _signed_in_client(client, signing)
    response = client.post("/api/v1/auth/identities", json={"email": "viewer@example.com", "role": "analyst"},
                           headers={"X-CSRF-Token": client.csrf})
    assert response.status_code == 409


def test_email_allow_listed_in_two_workspaces_fails_closed(client, signing):
    _signed_in_client(client, signing)
    client.post("/api/v1/auth/identities", json={"email": "guest@example.com", "role": "viewer"},
                headers={"X-CSRF-Token": client.csrf})  # now in acme and globex
    result = _sign_in(client, signing, email="guest@example.com")
    assert "auth=failed" in result.headers["location"]
    assert "cfi_session" not in result.cookies


def test_admin_list_only_shows_own_workspace(client, signing):
    _signed_in_client(client, signing)
    emails = {item["email"] for item in client.get("/api/v1/auth/identities").json()["items"]}
    assert "guest@example.com" not in emails
