"""Cross-tenant read isolation for tenant-owned list routes not covered elsewhere.

Each tenant seeds one record with a unique marker. A principal must see its own marker
and must never see another tenant's marker in any response body. Every response must
carry Cache-Control: no-store.
"""
import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import (
    BusinessBranch,
    BusinessProduct,
    Feedback,
    Tenant,
    WebhookEndpoint,
)
from cfi.db.session import get_db

READ_PATHS = (
    "/api/v1/catalog/branches",
    "/api/v1/catalog/products",
    "/api/v1/feedback",
    "/api/v1/webhooks/endpoints",
)


def _seed(db, tenant_id: str, marker: str) -> None:
    db.add(Tenant(id=tenant_id, name=f"Tenant {marker}"))
    db.flush()
    db.add(BusinessBranch(id=f"{marker}-branch", tenant_id=tenant_id, name=f"{marker}-branch-name", active=True))
    db.add(BusinessProduct(id=f"{marker}-product", tenant_id=tenant_id, name=f"{marker}-product-name", active=True))
    db.add(WebhookEndpoint(
        id=f"{marker}-endpoint", tenant_id=tenant_id,
        url="https://hooks.example.test/synthetic", event_types=["*"], active=True,
    ))
    text = f"{marker}-feedback-text"
    db.add(Feedback(
        id=f"{marker}-feedback", tenant_id=tenant_id, source="synthetic-test",
        external_id=f"{marker}-ext", rating=4, text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(), quality_status="validated",
    ))


def test_each_tenant_reads_only_its_own_records_with_no_store(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    _seed(db, "reads-a", "zeta-a")
    _seed(db, "reads-b", "zeta-b")
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            for tenant_id, own, foreign in (("reads-a", "zeta-a", "zeta-b"), ("reads-b", "zeta-b", "zeta-a")):
                app.dependency_overrides[get_tenant_principal] = lambda t=tenant_id: TenantPrincipal(t)
                for path in READ_PATHS:
                    response = client.get(path)
                    assert response.status_code == 200, (tenant_id, path, response.status_code)
                    assert response.headers.get("cache-control") == "no-store", path
                    assert foreign not in response.text, (tenant_id, path, "foreign marker leaked")
                    assert own in response.text, (tenant_id, path, "own record missing; test is vacuous")
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
