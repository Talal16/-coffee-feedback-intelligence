"""ensure_tenant is idempotent: a concurrent first request that loses the insert race must not fail."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import Tenant
from cfi.services.collection import ensure_tenant


def _session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)(), engine


def test_ensure_tenant_creates_missing_row_once():
    db, engine = _session()
    ensure_tenant(db, "new-owner")
    ensure_tenant(db, "new-owner")
    db.commit()
    assert db.get(Tenant, "new-owner") is not None
    assert db.query(Tenant).filter_by(id="new-owner").count() == 1
    db.close()
    engine.dispose()


def test_ensure_tenant_survives_insert_race_won_by_another_request(monkeypatch):
    db, engine = _session()
    # Another request inserts the same tenant after our existence check but before our insert.
    other = sessionmaker(bind=engine)()
    other.add(Tenant(id="racy-owner", name="racy-owner"))
    other.commit()
    other.close()

    real_get = db.get
    calls = {"n": 0}

    def get_then_miss(model, ident, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return None  # stale read: we believe the row is missing
        return real_get(model, ident, *args, **kwargs)

    monkeypatch.setattr(db, "get", get_then_miss)
    ensure_tenant(db, "racy-owner")  # must not raise IntegrityError
    db.commit()
    assert db.query(Tenant).filter_by(id="racy-owner").count() == 1
    db.close()
    engine.dispose()
