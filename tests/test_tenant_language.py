"""Per-owner dashboard language: defaults to English, persists per tenant, rejects unsupported values."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import AuditEvent, Tenant
from cfi.db.session import get_db
from cfi.services.tenant_settings import get_language


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="owner-a", name="Owner A"), Tenant(id="owner-b", name="Owner B")])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="admin")
    return db, engine


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_default_is_english_and_choice_persists_per_owner():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/settings/language").json() == {"language": "en"}

            put = client.put("/api/v1/settings/language", json={"language": "ar"})
            assert put.status_code == 200 and put.json() == {"language": "ar"}
            assert client.get("/api/v1/settings/language").json() == {"language": "ar"}

            # Other owners are unaffected.
            assert get_language(db, "owner-b") == "en"

            events = db.query(AuditEvent).filter_by(action="settings.language_updated").all()
            assert len(events) == 1 and events[0].event_metadata == {"language": "ar"}
    finally:
        _close(db, engine)


def test_unsupported_language_is_rejected_and_nothing_changes():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            assert client.put("/api/v1/settings/language", json={"language": "fr"}).status_code == 422
            assert client.put("/api/v1/settings/language", json={"language": ""}).status_code == 422
            assert get_language(db, "owner-a") == "en"
    finally:
        _close(db, engine)
