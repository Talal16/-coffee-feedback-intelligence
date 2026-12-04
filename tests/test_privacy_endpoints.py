from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback, Tenant
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch


def make_test_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_tenant_export_contains_only_authenticated_tenant_data():
    db = make_test_db()
    collect_feedback_batch(db, "privacy-a", "csv", [{"text": "tenant A"}], True)
    collect_feedback_batch(db, "privacy-b", "csv", [{"text": "tenant B"}], True)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("privacy-a")
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/privacy/export")
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("application/json")
            exported = response.json()
            assert exported["tenant"]["id"] == "privacy-a"
            assert len(exported["feedback"]) == 1
            assert exported["feedback"][0]["text"] == "tenant A"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_tenant_deletion_requires_confirmation_and_removes_tenant_records():
    db = make_test_db()
    collect_feedback_batch(db, "privacy-delete", "csv", [{"text": "delete me"}], True)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("privacy-delete")
    try:
        with TestClient(app) as client:
            denied = client.delete("/api/v1/privacy/data")
            assert denied.status_code == 400
            deleted = client.delete("/api/v1/privacy/data?confirm=true")
            assert deleted.status_code == 200
            assert deleted.json()["status"] == "deleted"
            assert db.get(Tenant, "privacy-delete") is None
            assert db.query(Feedback).filter_by(tenant_id="privacy-delete").count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
