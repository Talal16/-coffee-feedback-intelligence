"""Owner connection journey: transaction binding, scopes, denial, disconnect, GBP locations.

TEST DOUBLES ONLY. Every provider call here goes to a fake (monkeypatched exchange/revoke or an
httpx.MockTransport). Nothing in this file proves a live Google or Meta connection.
"""
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import APIKey, BusinessBranch, ConnectorAccount, Tenant
from cfi.db.session import get_db
from cfi.services import connector_oauth
from cfi.services.connector_config import enable_for_tenant, settings_for
from cfi.services.connector_tokens import decrypt_tokens
from cfi.services.connectors import gbp_locations

GBP = "google_business_profile"
SCOPE = "https://www.googleapis.com/auth/business.manage"
KEY = Fernet.generate_key().decode("ascii")
SETTINGS = Settings(
    cfi_connectors_enabled="google_business_profile,google_sheets",
    cfi_gbp_client_id="gbp-client-synthetic",
    cfi_gbp_client_secret="OPERATOR-SECRET-SYNTHETIC",
    cfi_oauth_state_secret="test-oauth-state-secret-0123456789abcdef",
    cfi_public_base_url="https://api.example.com",
    cfi_dashboard_base_url="https://dash.example.com",
    cfi_connector_encryption_key=KEY,
)
TENANT = "journey-tenant"
OTHER = "other-tenant"


@pytest.fixture
def env(monkeypatch):
    for target in ("cfi.api.routes.connectors.get_settings", "cfi.services.connector_tokens.get_settings",
                   "cfi.core.config.get_settings"):
        monkeypatch.setattr(target, lambda: SETTINGS)
    calls = {"exchange": [], "revoke": []}

    def fake_exchange(provider, **kwargs):  # TEST DOUBLE
        calls["exchange"].append(kwargs["client_secret"])
        return {"access_token": "SYN-ACCESS", "refresh_token": "SYN-REFRESH", "granted_scopes": [SCOPE]}

    def fake_revoke(provider, token, client=None):  # TEST DOUBLE
        calls["revoke"].append(token)
        return "revoked"

    monkeypatch.setattr(connector_oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(connector_oauth, "revoke_token", fake_revoke)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    for tid in (TENANT, OTHER):
        db.add(Tenant(id=tid, name=tid))
    db.add(BusinessBranch(id="br-maadi", tenant_id=TENANT, name="Synthetic Maadi"))
    db.add(BusinessBranch(id="br-other", tenant_id=OTHER, name="Other tenant branch"))
    db.commit()
    # The owner only flips a switch: no client id, no secret.
    enable_for_tenant(db, tenant_id=TENANT, provider=GBP, enabled=True)
    app.dependency_overrides[get_db] = lambda: (yield db)
    principal = {"value": TenantPrincipal(TENANT, role="owner")}
    app.dependency_overrides[get_tenant_principal] = lambda: principal["value"]
    with TestClient(app, base_url="https://testserver") as client:
        yield {"client": client, "db": db, "calls": calls, "principal": principal, "monkeypatch": monkeypatch}
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _start(client):
    response = client.post(f"/api/v1/connectors/{GBP}/authorize")
    assert response.status_code == 200, response.text
    return response.json()["authorization_url"].replace("https://api.example.com", "")


def _begin(client, begin):
    opened = client.get(begin, follow_redirects=False)
    assert opened.status_code == 302, opened.text
    return parse_qs(urlparse(opened.headers["location"]).query)


def _callback(client, state, **extra):
    return client.get(f"/api/v1/connectors/{GBP}/callback",
                      params={"code": "SYN-CODE", "state": state, **extra}, follow_redirects=False)


def _account(db):
    return db.query(ConnectorAccount).filter_by(tenant_id=TENANT, provider=GBP).one()


def test_owner_view_never_shows_technical_secret_fields(env):
    body = env["client"].get("/api/v1/connectors").json()
    text = str(body)
    assert "OPERATOR-SECRET-SYNTHETIC" not in text and "gbp-client-synthetic" not in text
    gbp = next(item for item in body["connectors"] if item["provider"] == GBP)["owner"]
    assert gbp["ready_to_connect"] is True and gbp["missing"] == []
    assert gbp["permission"]["scopes"] == [SCOPE]
    assert gbp["permission"]["scope_is_broader_than_use"] is True
    assert gbp["permission"]["operations"] == ["list_accounts", "list_locations", "read_reviews"]
    assert "gbp_api_access_approved" in gbp["prerequisites"]


def test_full_journey_uses_operator_secret_and_binds_browser(env, caplog):
    client = env["client"]
    caplog.set_level(logging.DEBUG)
    query = _begin(client, _start(client))
    assert query["code_challenge_method"] == ["S256"] and query["access_type"] == ["offline"]
    assert query["redirect_uri"] == [f"https://api.example.com/api/v1/connectors/{GBP}/callback"]
    response = _callback(client, query["state"][0])
    assert response.status_code == 200, response.text
    assert response.json() == {"provider": GBP, "status": "connected"}
    assert env["calls"]["exchange"] == ["OPERATOR-SECRET-SYNTHETIC"]
    account = _account(env["db"])
    assert account.status == "connected" and account.pending_verifier_encrypted is None
    # Never logged: the code, state or tokens.
    assert "SYN-CODE" not in caplog.text and "SYN-ACCESS" not in caplog.text
    assert query["state"][0] not in caplog.text


def test_access_log_redacts_code_and_state():
    from cfi.core.log_redaction import OAuthQueryRedactor
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4", "GET", f"/api/v1/connectors/{GBP}/callback?code=SYN-CODE&state=S",
                                "1.1", 200), None)
    OAuthQueryRedactor().filter(record)
    assert "SYN-CODE" not in record.getMessage() and "[redacted]" in record.getMessage()


def test_browser_navigation_returns_to_dashboard_with_short_result(env):
    client = env["client"]
    query = _begin(client, _start(client))
    response = client.get(f"/api/v1/connectors/{GBP}/callback",
                          params={"code": "SYN-CODE", "state": query["state"][0]},
                          headers={"accept": "text/html"}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == (
        f"https://dash.example.com/?connector={GBP}&connector_result=connected")
    assert "SYN-CODE" not in response.headers["location"]


def test_callback_from_another_browser_is_refused(env):
    client = env["client"]
    query = _begin(client, _start(client))
    client.cookies.clear()  # the callback arrives in a browser that never opened the begin link
    response = _callback(client, query["state"][0])
    assert response.status_code == 403 and response.json()["detail"] == "browser_mismatch"
    assert _account(env["db"]).status == "pending"
    assert env["calls"]["exchange"] == []


def test_replayed_state_and_reused_begin_link_are_refused(env):
    client = env["client"]
    begin = _start(client)
    query = _begin(client, begin)
    assert client.get(begin, follow_redirects=False).status_code == 400  # begin link is single-use
    assert _callback(client, query["state"][0]).status_code == 200
    replay = _callback(client, query["state"][0])
    assert replay.status_code == 400 and replay.json()["detail"] == "no_pending_authorization"


def test_state_from_an_older_transaction_is_refused(env):
    client = env["client"]
    old = _begin(client, _start(client))
    _begin(client, _start(client))  # owner pressed Connect again
    response = _callback(client, old["state"][0])
    assert response.status_code == 400 and response.json()["detail"] == "invalid_state"
    assert env["calls"]["exchange"] == []


def test_expired_begin_link_is_refused_and_cleared(env):
    client = env["client"]
    begin = _start(client)
    account = _account(env["db"])
    account.pending_started_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    env["db"].commit()
    response = client.get(begin, follow_redirects=False)
    assert response.status_code == 400 and response.json()["detail"] == "authorization_expired"
    assert _account(env["db"]).pending_verifier_encrypted is None


def test_revoked_initiator_cannot_complete(env):
    client, db = env["client"], env["db"]
    db.add(APIKey(id="key-1", tenant_id=TENANT, name="synthetic", key_hash="h" * 64, key_prefix="cfi_syn", role="admin"))
    db.commit()
    env["principal"]["value"] = TenantPrincipal(TENANT, role="admin", api_key_id="key-1")
    query = _begin(client, _start(client))
    db.get(APIKey, "key-1").revoked_at = datetime.now(timezone.utc)
    db.commit()
    response = _callback(client, query["state"][0])
    assert response.status_code == 403 and response.json()["detail"] == "initiator_not_valid"


@pytest.mark.parametrize("role", ["viewer", "analyst", "staff"])
def test_non_admin_roles_cannot_start(env, role):
    env["principal"]["value"] = TenantPrincipal(TENANT, role=role, branch_id="br-maadi")
    # The override bypasses the central gate, so the service check must hold on its own.
    response = env["client"].post(f"/api/v1/connectors/{GBP}/authorize")
    assert response.status_code == 403


def test_denied_consent_clears_pending_transaction(env):
    client = env["client"]
    query = _begin(client, _start(client))
    response = client.get(f"/api/v1/connectors/{GBP}/callback",
                          params={"error": "access_denied", "state": query["state"][0]})
    assert response.status_code == 400 and response.json()["detail"] == "authorization_denied"
    assert _account(env["db"]).pending_verifier_encrypted is None


def test_partial_grant_is_refused_and_revoked(env):
    client = env["client"]
    env["monkeypatch"].setattr(connector_oauth, "exchange_code", lambda provider, **kw: {
        "access_token": "SYN-ACCESS", "refresh_token": "SYN-REFRESH", "granted_scopes": ["openid"]})
    query = _begin(client, _start(client))
    response = _callback(client, query["state"][0])
    assert response.status_code == 409 and response.json()["detail"] == "scope_not_granted"
    assert env["calls"]["revoke"] == ["SYN-REFRESH"]
    assert _account(env["db"]).status != "connected"


def _connect(env):
    query = _begin(env["client"], _start(env["client"]))
    assert _callback(env["client"], query["state"][0]).status_code == 200


def test_disconnect_revokes_and_erases_everything(env):
    _connect(env)
    db = env["db"]
    from cfi.services.connector_config import update_settings
    update_settings(db, tenant_id=TENANT, provider=GBP, changes={
        "gbp_locations": [{"parent": "accounts/1/locations/2", "branch_id": "br-maadi"}],
        "collection_authorized": True})
    response = env["client"].post(f"/api/v1/connectors/{GBP}/disconnect")
    assert response.status_code == 200
    assert response.json()["provider_revocation"] == "revoked"
    assert env["calls"]["revoke"] == ["SYN-REFRESH"]
    account = _account(db)
    assert account.status == "revoked" and decrypt_tokens(account.encrypted_tokens) == {}
    assert account.pending_verifier_encrypted is None
    stored = settings_for(db, TENANT, GBP)
    assert "gbp_locations" not in stored and "collection_authorized" not in stored


def test_disconnect_erases_locally_even_if_provider_revocation_fails(env):
    _connect(env)
    env["monkeypatch"].setattr(connector_oauth, "revoke_token", lambda provider, token, client=None: "failed")
    response = env["client"].post(f"/api/v1/connectors/{GBP}/disconnect")
    assert response.json()["provider_revocation"] == "failed"
    assert decrypt_tokens(_account(env["db"]).encrypted_tokens) == {}


def test_hosted_owner_cannot_be_asked_for_a_secret(env):
    response = env["client"].put(f"/api/v1/connectors/{GBP}/config",
                                 json={"enabled": True, "client_id": "x", "client_secret": "y"})
    assert response.status_code == 422 and response.json()["detail"] == "secret_is_operator_managed"


# --- Google Business Profile discovery (MockTransport = TEST DOUBLE of Google's APIs) ---

def _google_double(pages_of_accounts=1, approved=True):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer SYN-ACCESS"
        if not approved:
            return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})
        if request.url.host == "mybusinessaccountmanagement.googleapis.com":
            assert request.url.params["pageSize"] == "20"
            return httpx.Response(200, json={"accounts": [{"name": "accounts/111"}],
                                             "nextPageToken": "more" if pages_of_accounts > 1 else None})
        assert request.url.params["readMask"]
        return httpx.Response(200, json={"locations": [
            {"name": "locations/1", "title": "Synthetic Cafe Maadi",
             "storefrontAddress": {"addressLines": ["1 Synthetic St"], "locality": "Cairo"},
             "metadata": {"hasVoiceOfMerchant": True}},
            {"name": "locations/2", "title": "Synthetic Cafe Maadi",  # same name, unverified
             "metadata": {"hasVoiceOfMerchant": False}},
        ]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_discovery_lists_eligible_and_reports_exclusions():
    found = gbp_locations.discover("SYN-ACCESS", client=_google_double())
    assert [item["parent"] for item in found["locations"]] == ["accounts/111/locations/1"]
    assert found["excluded"][0]["reason"] == "not_verified_or_no_voice_of_merchant"
    assert found["partial"] is False


def test_discovery_pagination_is_bounded_and_marked_partial():
    found = gbp_locations.discover("SYN-ACCESS", client=_google_double(pages_of_accounts=99))
    assert found["accounts_seen"] == gbp_locations.MAX_ACCOUNT_PAGES
    assert found["partial"] is True


def test_missing_api_approval_is_a_named_prerequisite():
    with pytest.raises(gbp_locations.GBPDiscoveryError, match="gbp_api_access_not_approved"):
        gbp_locations.discover("SYN-ACCESS", client=_google_double(approved=False))


def _patch_discovery(env):
    real = gbp_locations.discover
    env["monkeypatch"].setattr(gbp_locations, "discover",
                               lambda token: real(token, client=_google_double()))


def test_owner_confirms_each_location_and_authorizes_collection_separately(env):
    _connect(env)
    _patch_discovery(env)
    client = env["client"]
    listing = client.get(f"/api/v1/connectors/{GBP}/locations").json()
    assert listing["branches"] == [{"id": "br-maadi", "name": "Synthetic Maadi"}]
    assert len(listing["excluded"]) == 1
    url = f"/api/v1/connectors/{GBP}/locations"
    choice = {"parent": "accounts/111/locations/1", "branch_id": "br-maadi"}
    # Same name is not a mapping: the owner must confirm.
    assert client.put(url, json={"selections": [choice]}).json()["detail"] == "mapping_not_confirmed"
    assert client.put(url, json={"selections": [{**choice, "parent": "accounts/111/locations/2",
                                                 "confirmed": True}]}).json()["detail"] == "location_not_eligible"
    assert client.put(url, json={"selections": [{**choice, "branch_id": "br-other",
                                                 "confirmed": True}]}).json()["detail"] == "unknown_branch"
    saved = client.put(url, json={"selections": [{**choice, "confirmed": True}]}).json()
    assert saved["collection_authorized"] is False  # mapping alone is not consent to collect
    saved = client.put(url, json={"selections": [{**choice, "confirmed": True}],
                                  "collection_authorized": True}).json()
    assert saved["collection_authorized"] is True
    assert settings_for(env["db"], TENANT, GBP)["gbp_locations"] == [choice]


def test_locations_need_a_connection(env):
    response = env["client"].get(f"/api/v1/connectors/{GBP}/locations")
    assert response.status_code == 409 and response.json()["detail"] == "connector_not_connected"
