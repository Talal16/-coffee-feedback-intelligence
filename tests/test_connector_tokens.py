"""Encrypted connector token storage. Synthetic token values only."""
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import ConnectorAccount, Tenant
from cfi.services.connector_tokens import ConnectorKeyError, decrypt_tokens, encrypt_tokens


def _use_key(monkeypatch, key: str) -> None:
    settings = Settings(cfi_connector_encryption_key=key)
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: settings)


def test_round_trip_and_no_plaintext_in_ciphertext(monkeypatch):
    _use_key(monkeypatch, Fernet.generate_key().decode())
    tokens = {"access_token": "SYNTHETIC-ACCESS-1", "refresh_token": "SYNTHETIC-REFRESH-1"}
    ciphertext = encrypt_tokens(tokens)
    assert "SYNTHETIC-ACCESS-1" not in ciphertext
    assert "SYNTHETIC-REFRESH-1" not in ciphertext
    assert decrypt_tokens(ciphertext) == tokens


def test_missing_or_wrong_key_fails_closed(monkeypatch):
    _use_key(monkeypatch, "")
    with pytest.raises(ConnectorKeyError):
        encrypt_tokens({"access_token": "x"})
    _use_key(monkeypatch, "not-a-fernet-key")
    with pytest.raises(ConnectorKeyError):
        encrypt_tokens({"access_token": "x"})
    _use_key(monkeypatch, Fernet.generate_key().decode())
    ciphertext = encrypt_tokens({"access_token": "x"})
    _use_key(monkeypatch, Fernet.generate_key().decode())
    with pytest.raises(ConnectorKeyError):
        decrypt_tokens(ciphertext)


def test_connector_account_is_tenant_scoped_and_stores_only_ciphertext(monkeypatch):
    _use_key(monkeypatch, Fernet.generate_key().decode())
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="conn-a", name="A"), Tenant(id="conn-b", name="B")])
    db.add(ConnectorAccount(
        id="acct-a", tenant_id="conn-a", provider="example", scopes=["reviews.read"],
        encrypted_tokens=encrypt_tokens({"access_token": "SYNTHETIC-ACCESS-2"}),
    ))
    db.commit()
    stored = db.query(ConnectorAccount).filter_by(tenant_id="conn-a").one()
    assert "SYNTHETIC-ACCESS-2" not in stored.encrypted_tokens
    assert db.query(ConnectorAccount).filter_by(tenant_id="conn-b").count() == 0
    db.close()
    engine.dispose()
