import pytest
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import PublicRateLimit, Tenant
from cfi.services.rate_limit import consume_public_rate_limit


def test_public_rate_limit_is_atomic_and_scoped_by_target_and_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    # Exercise one complete window deterministically, then cross its boundary.
    clock = SimpleNamespace(time=lambda: 120)
    monkeypatch.setattr("cfi.services.rate_limit.time", clock)
    db.add(Tenant(id="second", name="Other tenant"))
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
        assert consume_public_rate_limit(db, "second", "qr:target-a", "203.0.113.10") == 1
        clock.time = lambda: 179
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.10") == 7
        clock.time = lambda: 180
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.10") == 1
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-a", "203.0.113.11") == 1
        assert consume_public_rate_limit(db, "rate-tenant", "qr:target-b", "203.0.113.10") == 1
    finally:
        db.close()
        engine.dispose()


def test_old_rate_limit_buckets_are_expired(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="retention-tenant", name="Retention Tenant"))
    db.add(PublicRateLimit(
        bucket_key="old-bucket",
        tenant_id="retention-tenant",
        window_start=datetime.now(timezone.utc) - timedelta(days=2),
        request_count=1,
        updated_at=datetime.now(timezone.utc) - timedelta(days=2),
    ))
    db.commit()
    from cfi.core.config import Settings
    monkeypatch.setattr(
        "cfi.services.rate_limit.get_settings",
        lambda: Settings(app_env="development"),
    )
    consume_public_rate_limit(db, "retention-tenant", "qr:target", "203.0.113.12")
    assert db.get(PublicRateLimit, "old-bucket") is None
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
