from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db


def test_qr_target_must_reference_active_branch_in_same_tenant():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("qr-tenant-a")
    try:
        with TestClient(app) as client:
            branch = client.post(
                "/api/v1/catalog/branches",
                json={"name": "Nasr City"},
            ).json()
            created = client.post(
                "/api/v1/qr/targets",
                json={"label": "Nasr City counter", "branch_id": branch["id"]},
            )
            assert created.status_code == 201

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("qr-tenant-b")
            rejected = client.post(
                "/api/v1/qr/targets",
                json={"label": "Foreign branch", "branch_id": branch["id"]},
            )
            assert rejected.status_code == 422
    finally:
        app.dependency_overrides.clear()
        db.close()
