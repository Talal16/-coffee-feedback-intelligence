from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db


def test_branch_and_product_catalog_are_tenant_scoped():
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
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("catalog-tenant-a")
    try:
        with TestClient(app) as client:
            branch_response = client.post(
                "/api/v1/catalog/branches",
                json={"name": "Heliopolis", "address": "Cairo", "timezone": "Africa/Cairo"},
            )
            product_response = client.post(
                "/api/v1/catalog/products",
                json={"name": "Flat White", "category": "Coffee"},
            )
            assert branch_response.status_code == 201
            assert product_response.status_code == 201
            branch_id = branch_response.json()["id"]
            product_id = product_response.json()["id"]
            assert len(client.get("/api/v1/catalog/branches").json()) == 1
            assert len(client.get("/api/v1/catalog/products").json()) == 1

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("catalog-tenant-b")
            assert client.get("/api/v1/catalog/branches").json() == []
            assert client.get("/api/v1/catalog/products").json() == []
            assert client.patch(
                f"/api/v1/catalog/branches/{branch_id}", json={"active": False}
            ).status_code == 404
            assert client.patch(
                f"/api/v1/catalog/products/{product_id}", json={"active": False}
            ).status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()
