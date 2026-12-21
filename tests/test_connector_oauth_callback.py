"""Connector authorize and callback: PKCE verifier stored encrypted, used once, connected only
after a successful token exchange. The callback is reachable without an API key; state is the
authentication. Authorize is admin-only through the central gate.
"""
import json
from urllib.parse import parse_qs, urlparse

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import cfi.services.connector_worker as worker
from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import ConnectorAccount, Tenant
from cfi.db.session import get_db
from cfi.services.connector_config import set_config
from cfi.services.oauth_exchange import TokenExchangeError

KEY = Fernet.generate_key().decode("ascii")
SETTINGS = Settings(
    cfi_connectors_enabled="google_business_profile,google_sheets",
    cfi_gbp_client_id="gbp-client-123",
    cfi_google_sheets_client_id="sheets-client-456",
    cfi_oauth_state_secret="test-oauth-state-secret-0123456789abcdef",
    cfi_public_base_url="https://api.example.com",
    cfi_connector_encryption_key=KEY,
)


def _setup(monkeypatch, *, configure_gbp=True):
    monkeypatch.setattr("cfi.api.routes.connectors.get_settings", lambda: SETTINGS)
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: SETTINGS)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="oauth-tenant", name="OAuth Tenant"))
    db.commit()
    if configure_gbp:
        set_config(db, tenant_id="oauth-tenant", provider="google_business_profile", enabled=True,
                   client_id="gbp-client-123", client_secret="gbp-secret-value",
                   settings={"location_parent": "accounts/1/locations/2"})
        db.commit()
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    return db, engine


def _admin():
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("oauth-tenant", role="admin")


def _viewer():
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("oauth-tenant", role="viewer")


def _authorize(client, provider="google_business_profile"):
    """Start, then open the one-time begin link as the owner's browser would. Returns the
    provider consent URL; the client keeps the HttpOnly binding cookie for the callback."""
    response = client.post(f"/api/v1/connectors/{provider}/authorize")
    assert response.status_code == 200, response.text
    begin = response.json()["authorization_url"]
    assert begin.startswith(f"https://api.example.com/api/v1/connectors/{provider}/begin?txn=")
    opened = client.get(begin.replace("https://api.example.com", ""), follow_redirects=False)
    assert opened.status_code == 302, opened.text
    assert "httponly" in opened.headers["set-cookie"].lower()
    return opened.headers["location"]


def _state_from(url):
    return parse_qs(urlparse(url).query)["state"][0]


def test_authorize_stores_encrypted_verifier_and_returns_pkce_url(monkeypatch):
    db, engine = _setup(monkeypatch)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            _admin()
            url = _authorize(client)
            query = parse_qs(urlparse(url).query)
            assert query["code_challenge_method"] == ["S256"]
            assert query["client_id"] == ["gbp-client-123"]
            assert query["redirect_uri"] == [
                "https://api.example.com/api/v1/connectors/google_business_profile/callback"
            ]
            account = db.query(ConnectorAccount).filter_by(tenant_id="oauth-tenant").one()
            assert account.status == "pending"
            assert account.pending_verifier_encrypted
            # The stored value is ciphertext, not the verifier or the challenge.
            assert query["code_challenge"][0] not in account.pending_verifier_encrypted
            assert "code_verifier" not in account.pending_verifier_encrypted
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_authorize_refuses_connector_that_is_not_ready(monkeypatch):
    db, engine = _setup(monkeypatch, configure_gbp=False)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            _admin()
            response = client.post("/api/v1/connectors/google_business_profile/authorize")
            assert response.status_code == 409
            assert response.json()["detail"] == "connector_not_ready"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_callback_connects_without_api_key_and_clears_verifier_once(monkeypatch):
    db, engine = _setup(monkeypatch)
    seen = {}

    def fake_exchange(provider, **kwargs):
        seen["verifier"] = kwargs["code_verifier"]
        return {"access_token": "access-token-value", "refresh_token": "refresh-value",
                "granted_scopes": ["https://www.googleapis.com/auth/business.manage"]}

    monkeypatch.setattr("cfi.services.connector_oauth.exchange_code", fake_exchange)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            _admin()
            state = _state_from(_authorize(client))
            app.dependency_overrides.pop(get_tenant_principal, None)  # owner's browser: no API key

            response = client.get("/api/v1/connectors/google_business_profile/callback",
                                  params={"code": "auth-code-1", "state": state})
            assert response.status_code == 200, response.text
            assert response.json() == {"provider": "google_business_profile", "status": "connected"}
            assert seen["verifier"]

            account = db.query(ConnectorAccount).filter_by(tenant_id="oauth-tenant").one()
            assert account.status == "connected"
            assert account.pending_verifier_encrypted is None
            assert "access-token-value" not in account.encrypted_tokens

            # Replay with the same state is refused: the verifier was used once.
            replay = client.get("/api/v1/connectors/google_business_profile/callback",
                                params={"code": "auth-code-1", "state": state})
            assert replay.status_code == 400
            assert replay.json()["detail"] == "no_pending_authorization"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_callback_rejects_tampered_wrong_provider_and_denied(monkeypatch):
    db, engine = _setup(monkeypatch)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            _admin()
            state = _state_from(_authorize(client))
            app.dependency_overrides.pop(get_tenant_principal, None)

            tampered = state[:-2] + ("AA" if not state.endswith("AA") else "BB")
            r1 = client.get("/api/v1/connectors/google_business_profile/callback",
                            params={"code": "c", "state": tampered})
            assert r1.status_code == 400 and r1.json()["detail"] == "invalid_state"

            r2 = client.get("/api/v1/connectors/google_sheets/callback",
                            params={"code": "c", "state": state})
            assert r2.status_code == 400 and r2.json()["detail"] == "invalid_state"

            r3 = client.get("/api/v1/connectors/google_business_profile/callback",
                            params={"error": "access_denied"})
            assert r3.status_code == 400 and r3.json()["detail"] == "authorization_denied"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_failed_token_exchange_leaves_account_not_connected(monkeypatch):
    db, engine = _setup(monkeypatch)

    def failing_exchange(provider, **kwargs):
        raise TokenExchangeError("token_exchange_http_400")

    monkeypatch.setattr("cfi.services.connector_oauth.exchange_code", failing_exchange)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            _admin()
            state = _state_from(_authorize(client))
            app.dependency_overrides.pop(get_tenant_principal, None)
            response = client.get("/api/v1/connectors/google_business_profile/callback",
                                  params={"code": "c", "state": state})
            assert response.status_code == 409
            assert response.json()["detail"] == "token_exchange_http_400"
            account = db.query(ConnectorAccount).filter_by(tenant_id="oauth-tenant").one()
            assert account.status == "pending"
            assert account.last_error_code == "token_exchange_http_400"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_worker_prints_counts_only(monkeypatch, capsys):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    try:
        assert worker.main() == 0
        out = json.loads(capsys.readouterr().out)
        assert out == {"by_status": {}, "processed": 0}
    finally:
        engine.dispose()
