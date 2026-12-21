"""DB-backed connector config, OAuth code exchange, and the due-source scheduler.

Synthetic values only; the token endpoint is a mock transport. No network.
"""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import ConnectorAccount, Feedback, Tenant
from cfi.services.connector_config import client_secret, public_view, ready_providers, set_config
from cfi.services.connector_platform import record_verified_connection
from cfi.services.connector_scheduler import run_due_syncs
from cfi.services.features import set_feature
from cfi.services.connectors import google_business_profile as gbp
from cfi.services.oauth_exchange import TokenExchangeError, exchange_code

GBP = "google_business_profile"
PARENT = "accounts/111/locations/222"
SECRET = "SYNTHETIC-CLIENT-SECRET"


@pytest.fixture
def db(monkeypatch):
    settings = Settings(cfi_connector_encryption_key=Fernet.generate_key().decode())
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: settings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([Tenant(id="cfg-a", name="A"), Tenant(id="cfg-b", name="B")])
    session.commit()
    yield session
    session.close()
    engine.dispose()


def test_config_is_per_tenant_and_never_returns_the_secret(db):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings={"location_parent": PARENT})
    view = public_view(db, "cfg-a", GBP)
    assert view["enabled"] is True and view["secret_set"] is True
    assert SECRET not in str(view)
    assert client_secret(db, "cfg-a", GBP) == SECRET
    assert public_view(db, "cfg-b", GBP)["enabled"] is False
    assert ready_providers(db, "cfg-b") == set()


def test_ready_needs_enabled_client_id_and_secret(db):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a")
    assert ready_providers(db, "cfg-a") == set()  # no secret yet
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET)
    assert ready_providers(db, "cfg-a") == {GBP}


def test_unknown_provider_cannot_be_configured(db):
    with pytest.raises(ValueError, match="unknown_provider"):
        set_config(db, tenant_id="cfg-a", provider="made_up", enabled=True, client_id="x")


def _exchange_client(status=200, body=None):
    def handler(request):
        assert request.url.scheme == "https"
        return httpx.Response(status, json=body if body is not None else {
            "access_token": "SYNTHETIC-ACCESS", "refresh_token": "SYNTHETIC-REFRESH", "expires_in": 3600,
            "id_token": "ignored"})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_code_exchange_returns_only_token_fields():
    tokens = exchange_code(GBP, code="SYNTHETIC-CODE", code_verifier="v" * 50,
                           redirect_uri="https://cfi.example.test/cb", client_id="c",
                           client_secret=SECRET, client=_exchange_client())
    assert tokens == {"access_token": "SYNTHETIC-ACCESS", "refresh_token": "SYNTHETIC-REFRESH", "expires_in": 3600}


def test_exchange_errors_carry_codes_only():
    with pytest.raises(TokenExchangeError) as info:
        exchange_code(GBP, code="SYNTHETIC-CODE", code_verifier="v" * 50,
                      redirect_uri="https://cfi.example.test/cb", client_id="c",
                      client_secret=SECRET, client=_exchange_client(400, {"error": SECRET}))
    assert str(info.value) == "token_exchange_http_400"
    assert SECRET not in str(info.value)


def test_exchange_refuses_non_https_redirect_and_short_verifier():
    with pytest.raises(ValueError, match="https_required"):
        exchange_code(GBP, code="c", code_verifier="v" * 50, redirect_uri="http://insecure",
                      client_id="c", client_secret=SECRET, client=_exchange_client())
    with pytest.raises(ValueError, match="invalid_code_verifier"):
        exchange_code(GBP, code="c", code_verifier="short", redirect_uri="https://ok",
                      client_id="c", client_secret=SECRET, client=_exchange_client())


def _connect_gbp(db, tenant="cfg-a"):
    record_verified_connection(db, tenant_id=tenant, provider=GBP, scopes=["s"],
                               tokens={"access_token": "SYNTHETIC-ACCESS"},
                               enabled_keys={GBP}, verified=True)


# Owner-confirmed location→branch pair and separate consent to collect (synthetic ids).
_CONSENTED = {"gbp_locations": [{"parent": PARENT, "branch_id": "branch-synthetic"}],
              "collection_authorized": True}


def test_scheduler_syncs_due_configured_source_and_respects_interval(db, monkeypatch):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings=_CONSENTED)
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)  # owner turned sync on
    calls = []

    def fake_fetch(parent, token):
        calls.append((parent, token))
        return [{"external_id": f"{PARENT}/reviews/r1", "rating": 4, "text": "Synthetic ok"}]

    monkeypatch.setattr(gbp, "fetch_reviews", fake_fetch)
    now = datetime.now(timezone.utc)
    first = run_due_syncs(db, now=now, min_interval_minutes=60)
    assert first[0]["status"] == "ok"
    assert calls == [(PARENT, "SYNTHETIC-ACCESS")]
    assert db.query(Feedback).filter_by(tenant_id="cfg-a").count() == 1
    assert db.query(Feedback).filter_by(tenant_id="cfg-a").one().branch_id == "branch-synthetic"

    second = run_due_syncs(db, now=now + timedelta(minutes=10), min_interval_minutes=60)
    assert second == []  # not due yet
    assert len(calls) == 1


def test_scheduler_skips_sources_whose_tenant_has_not_enabled_or_configured(db, monkeypatch):
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)  # owner turned sync on
    monkeypatch.setattr(gbp, "fetch_reviews", lambda p, t: (_ for _ in ()).throw(AssertionError("no call")))
    results = run_due_syncs(db)
    assert results == [{"tenant_id": "cfg-a", "provider": GBP,
                        "status": "skipped", "reason": "not_enabled_or_not_configured"}]
    assert db.query(ConnectorAccount).filter_by(tenant_id="cfg-a").one().last_sync_at is None


def test_scheduler_skips_when_required_setting_missing(db, monkeypatch):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings={})
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)  # owner turned sync on
    monkeypatch.setattr(gbp, "fetch_reviews", lambda p, t: (_ for _ in ()).throw(AssertionError("no call")))
    results = run_due_syncs(db)
    assert results[0]["reason"] == "missing_settings"


def test_scheduler_does_not_collect_without_separate_consent(db, monkeypatch):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings={**_CONSENTED, "collection_authorized": False})
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)
    monkeypatch.setattr(gbp, "fetch_reviews", lambda p, t: (_ for _ in ()).throw(AssertionError("no call")))
    assert run_due_syncs(db)[0]["reason"] == "collection_not_authorized"


def test_scheduler_ignores_legacy_typed_location_parent(db, monkeypatch):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings={"location_parent": PARENT})
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)
    monkeypatch.setattr(gbp, "fetch_reviews", lambda p, t: (_ for _ in ()).throw(AssertionError("no call")))
    assert run_due_syncs(db)[0]["reason"] == "missing_settings"


def test_scheduler_failure_is_recorded_with_code(db, monkeypatch):
    set_config(db, tenant_id="cfg-a", provider=GBP, enabled=True, client_id="client-a",
               client_secret=SECRET, settings=_CONSENTED)
    _connect_gbp(db)
    set_feature(db, "cfg-a", "connectors_sync", True)  # owner turned sync on

    def down(parent, token):
        raise gbp.ConnectorAPIError("provider_http_503")

    monkeypatch.setattr(gbp, "fetch_reviews", down)
    result = run_due_syncs(db)[0]
    assert result["status"] == "failed"
    assert result["error_code"] == "connectorapierror"
