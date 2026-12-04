from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch


def test_quality_validation_enqueues_deterministic_analysis():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    collect_feedback_batch(
        db, "quality-job-tenant", "csv",
        [{"external_id": "quality-job-1", "rating": 4, "text": "Good coffee"}], True,
    )

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("quality-job-tenant")
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/quality/validate")
            assert response.status_code == 200
            result = response.json()
            assert result["accepted_count"] == 1
            assert result["analysis_job"]["status"] == "pending"
            job_status = client.get(f"/api/v1/analysis/jobs/{result['analysis_job']['job_id']}")
            assert job_status.json()["status"] == "pending"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_analysis_job_endpoints_are_tenant_scoped():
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
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-jobs-a")
    try:
        with TestClient(app) as client:
            queued = client.post("/api/v1/analysis/jobs")
            assert queued.status_code == 202
            job = queued.json()
            assert job["status"] == "pending"
            status = client.get(f"/api/v1/analysis/jobs/{job['job_id']}")
            assert status.status_code == 200
            assert status.json()["job_type"] == "analysis.baseline"

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-jobs-b")
            hidden = client.get(f"/api/v1/analysis/jobs/{job['job_id']}")
            assert hidden.status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()
