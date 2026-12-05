"""Cross-tenant IDOR tests for tenant-owned routes not covered by test_tenant_isolation_idors.py.

Covers branch and product updates, analysis job reads, and webhook endpoint disabling.
Two tenant principals share one database; a foreign identifier must return 404 and must
not mutate the owning tenant's record.
"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import (
    AnalysisJob,
    BusinessBranch,
    BusinessProduct,
    Tenant,
    WebhookEndpoint,
)
from cfi.db.session import get_db


def test_foreign_branch_product_job_and_endpoint_ids_are_denied():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([
        Tenant(id="remaining-a", name="Tenant A"),
        Tenant(id="remaining-b", name="Tenant B"),
    ])
    db.flush()

    branch = BusinessBranch(
        id="branch-owned-by-a",
        tenant_id="remaining-a",
        name="A Branch",
        active=True,
    )
    product = BusinessProduct(
        id="product-owned-by-a",
        tenant_id="remaining-a",
        name="A Product",
        active=True,
    )
    job = AnalysisJob(
        id="job-owned-by-a",
        tenant_id="remaining-a",
        job_type="analysis",
        status="pending",
        dedupe_key="remaining-a-job",
        payload={},
        attempts=0,
        max_attempts=5,
    )
    endpoint = WebhookEndpoint(
        id="endpoint-remaining-a",
        tenant_id="remaining-a",
        url="https://hooks.example.com/cfi-remaining",
        event_types=["order.created"],
        active=True,
    )
    db.add_all([branch, product, job, endpoint])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("remaining-b")
    try:
        with TestClient(app) as client:
            assert client.patch(
                f"/api/v1/catalog/branches/{branch.id}", json={"name": "Hijacked"}
            ).status_code == 404
            assert client.patch(
                f"/api/v1/catalog/products/{product.id}", json={"name": "Hijacked"}
            ).status_code == 404
            assert client.get(f"/api/v1/analysis/jobs/{job.id}").status_code == 404
            assert client.delete(f"/api/v1/webhooks/endpoints/{endpoint.id}").status_code == 404

            # Foreign records are unchanged.
            db.refresh(branch)
            db.refresh(product)
            db.refresh(job)
            db.refresh(endpoint)
            assert branch.name == "A Branch"
            assert product.name == "A Product"
            assert job.status == "pending"
            assert endpoint.active is True

            # The owning tenant still reaches its own records.
            app.dependency_overrides[get_tenant_principal] = (
                lambda: TenantPrincipal("remaining-a")
            )
            assert client.patch(
                f"/api/v1/catalog/branches/{branch.id}", json={"name": "A Branch 2"}
            ).status_code == 200
            assert client.get(f"/api/v1/analysis/jobs/{job.id}").status_code == 200
            assert client.delete(
                f"/api/v1/webhooks/endpoints/{endpoint.id}"
            ).status_code == 204
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
