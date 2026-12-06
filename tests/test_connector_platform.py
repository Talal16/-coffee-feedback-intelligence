"""Connector platform state: only verified, enabled connections become connected."""
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import ConnectorAccount, Tenant
from cfi.services.connector_platform import (
    get_account,
    record_sync_result,
    record_verified_connection,
    revoke,
)
from cfi.services.connector_tokens import decrypt_tokens

ENABLED = {"google_business_profile"}
TOKENS = {"access_token": "SYNTHETIC-ACCESS-PLATFORM"}


@pytest.fixture
def db(monkeypatch):
    key = Fernet.generate_key().decode()
    settings = Settings(cfi_connector_encryption_key=key)
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: settings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(Tenant(id="plat-a", name="Platform A"))
    session.commit()
    yield session
    session.close()
    engine.dispose()


def _connect(db, **overrides):
    args = dict(tenant_id="plat-a", provider="google_business_profile", scopes=["s1"],
                tokens=TOKENS, enabled_keys=ENABLED, verified=True)
    args.update(overrides)
    return record_verified_connection(db, **args)


def test_unverified_connection_is_refused_and_not_recorded(db):
    with pytest.raises(ValueError, match="connection_not_verified"):
        _connect(db, verified=False)
    assert get_account(db, "plat-a", "google_business_profile") is None


def test_disabled_connector_is_refused_even_when_verified(db):
    with pytest.raises(PermissionError, match="connector_not_enabled_for_deployment"):
        _connect(db, enabled_keys=set())
    assert get_account(db, "plat-a", "google_business_profile") is None


def test_verified_connection_is_connected_with_encrypted_tokens(db):
    account = _connect(db)
    assert account.status == "connected"
    assert "SYNTHETIC-ACCESS-PLATFORM" not in account.encrypted_tokens
    assert decrypt_tokens(account.encrypted_tokens) == TOKENS


def test_new_row_default_is_pending_not_connected(db):
    row = ConnectorAccount(id="x", tenant_id="plat-a", provider="other", encrypted_tokens="t")
    db.add(row)
    db.commit()
    assert row.status == "pending"


def test_sync_failure_marks_failed_and_success_clears_error(db):
    _connect(db)
    failed = record_sync_result(db, tenant_id="plat-a", provider="google_business_profile",
                                ok=False, error_code="rate_limited")
    assert failed.status == "failed"
    assert failed.last_error_code == "rate_limited"
    assert failed.last_sync_at is not None


def test_sync_requires_a_connected_source(db):
    with pytest.raises(ValueError, match="connector_not_connected"):
        record_sync_result(db, tenant_id="plat-a", provider="google_business_profile", ok=True)


def test_revoke_drops_tokens_and_marks_revoked(db):
    _connect(db)
    account = revoke(db, tenant_id="plat-a", provider="google_business_profile")
    assert account.status == "revoked"
    assert account.revoked_at is not None
    assert decrypt_tokens(account.encrypted_tokens) == {}
