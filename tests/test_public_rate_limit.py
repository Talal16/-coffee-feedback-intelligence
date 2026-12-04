import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant
from cfi.services.rate_limit import consume_public_rate_limit


def test_public_rate_limit_is_atomic_and_scoped_by_target_and_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="rate-tenant", name="Rate Tenant"))
    db.commit()
    monkeypatch.setattr(
        "cfi.services.rate_limit.get_settings",
        lambda: Settings(app_env="development"),
    )
    try:
        counts = [
            consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.10", limit=5)
            for _ in range(6)
        ]
        assert counts == [1, 2, 3, 4, 5, 6]
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.11") == 1
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-b", "203.0.113.10") == 1
    finally:
        db.close()
        engine.dispose()


def test_production_rate_limit_fails_closed_without_secret(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="rate-tenant", name="Rate Tenant"))
    db.commit()
    monkeypatch.setattr(
        "cfi.services.rate_limit.get_settings",
        lambda: Settings(app_env="production", cfi_rate_limit_secret=""),
    )
    try:
        with pytest.raises(RuntimeError):
            consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.10")
    finally:
        db.close()
        engine.dispose()
