from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback
from cfi.db.session import get_db


def make_test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_csv_import_requires_explicit_permission_and_preserves_tenant_scope():
    db = make_test_session()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-import-test")
    try:
        with TestClient(app) as client:
            denied = client.post(
                "/api/v1/imports/csv",
                files={"file": ("feedback.csv", "rating,text\\n5,Great coffee\\n", "text/csv")},
            )
            assert denied.status_code == 403

            accepted = client.post(
                "/api/v1/imports/csv?permissions_verified=true",
                files={"file": (
                    "feedback.csv",
                    "external_id,rating,text\\nsource-1,5,Great coffee\\n",
                    "text/csv",
                )},
            )
            assert accepted.status_code == 200
            body = accepted.json()
            assert body["records_received"] == 1
            assert body["records_collected"] == 1
            assert body["analysis_status"] == "pending"

            rows = db.query(Feedback).all()
            assert len(rows) == 1
            assert rows[0].tenant_id == "tenant-import-test"
            assert rows[0].raw_payload["external_id"] == "source-1"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_csv_import_rejects_missing_required_headers():
    db = make_test_session()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-import-test")
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/imports/csv?permissions_verified=true",
                files={"file": ("feedback.csv", "review\\nGreat\\n", "text/csv")},
            )
            assert response.status_code == 422
            assert "Missing required columns" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
        db.close()
