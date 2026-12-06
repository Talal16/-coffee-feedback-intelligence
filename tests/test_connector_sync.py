"""Connector sync: ingests through the shared collection path, dedupes, records outcomes."""
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Feedback, Tenant
from cfi.services.connector_platform import record_verified_connection, revoke
from cfi.services.connector_sync import sync_connected_source

PROVIDER = "google_business_profile"
TOKENS = {"access_token": "SYNTHETIC-ACCESS-SYNC"}


@pytest.fixture
def db(monkeypatch):
    settings = Settings(cfi_connector_encryption_key=Fernet.generate_key().decode())
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: settings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(Tenant(id="sync-a", name="Sync A"))
    session.commit()
    yield session
    session.close()
    engine.dispose()


def _connect(db):
    record_verified_connection(db, tenant_id="sync-a", provider=PROVIDER, scopes=["s"],
                               tokens=TOKENS, enabled_keys={PROVIDER}, verified=True)


def _records():
    return [
        {"external_id": "rev-1", "rating": 5, "text": "Synthetic great"},
        {"external_id": "rev-2", "rating": 2, "text": "Synthetic slow"},
    ]


def test_connected_source_ingests_and_replay_is_deduplicated(db):
    _connect(db)
    seen_tokens = []

    def fetch(token):
        seen_tokens.append(token)
        return _records()

    first = sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=fetch)
    again = sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=fetch)
    assert first["status"] == "ok"
    assert first["records_collected"] == 2
    assert again["records_duplicate"] == 2
    assert db.query(Feedback).filter_by(tenant_id="sync-a").count() == 2
    assert seen_tokens == ["SYNTHETIC-ACCESS-SYNC", "SYNTHETIC-ACCESS-SYNC"]


def test_pending_or_revoked_source_cannot_sync(db):
    with pytest.raises(ValueError, match="connector_not_connected"):
        sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=lambda t: [])
    _connect(db)
    revoke(db, tenant_id="sync-a", provider=PROVIDER)
    with pytest.raises(ValueError, match="connector_not_connected"):
        sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=lambda t: [])


def test_adapter_failure_is_recorded_with_code_and_nothing_is_ingested(db):
    _connect(db)

    class ProviderFailure(RuntimeError):
        pass

    def fetch(token):
        raise ProviderFailure("token echo SYNTHETIC-ACCESS-SYNC")

    result = sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=fetch)
    assert result == {"status": "failed", "error_code": "providerfailure"}
    assert "SYNTHETIC-ACCESS-SYNC" not in str(result)
    assert db.query(Feedback).filter_by(tenant_id="sync-a").count() == 0
    from cfi.services.connector_platform import get_account
    assert get_account(db, "sync-a", PROVIDER).status == "failed"


def test_failed_source_can_retry_and_returns_to_connected(db):
    _connect(db)

    def boom(token):
        raise RuntimeError("temporary")

    assert sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=boom)["status"] == "failed"
    ok = sync_connected_source(db, tenant_id="sync-a", provider=PROVIDER, fetch=lambda t: _records())
    assert ok["status"] == "ok"
    from cfi.services.connector_platform import get_account
    assert get_account(db, "sync-a", PROVIDER).status == "connected"
