from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import AnalysisRun
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch
from cfi.services.quality import validate_pending_feedback
from cfi.services.jobs import enqueue_baseline_analysis


def make_test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_dashboard_insights_auto_refresh_once_when_validated_data_is_stale():
    db = make_test_session()
    collect_feedback_batch(
        db,
        "tenant-insights",
        "csv",
        [{"external_id": "feedback-1", "rating": 2, "text": "Service was slow"}],
        True,
    )
    validate_pending_feedback(db, "tenant-insights")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-insights")
    try:
        with TestClient(app) as client:
            first = client.get("/api/v1/insights/latest")
            assert first.status_code == 200
            assert first.json()["analysis_status"] == "fresh"
            assert first.json()["auto_refreshed"] is True
            assert first.json()["analysis"]["records_covered"] == 1

            second = client.get("/api/v1/insights/latest")
            assert second.status_code == 200
            assert second.json()["auto_refreshed"] is False
            assert db.query(AnalysisRun).filter_by(tenant_id="tenant-insights").count() == 1
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_dashboard_does_not_duplicate_analysis_when_worker_job_is_pending():
    db = make_test_session()
    collect_feedback_batch(
        db, "tenant-queued", "csv",
        [{"external_id": "queued-1", "rating": 4, "text": "Good coffee"}], True,
    )
    validate_pending_feedback(db, "tenant-queued")
    job = enqueue_baseline_analysis(db, "tenant-queued", "validated-feedback-baseline")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-queued")
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/insights/latest")
            assert response.status_code == 200
            assert response.json()["analysis_status"] == "queued"
            assert response.json()["job_id"] == job.id
            assert response.json()["analysis"] is None
            assert db.query(AnalysisRun).filter_by(tenant_id="tenant-queued").count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_dashboard_does_not_analyze_unvalidated_feedback():
    db = make_test_session()
    collect_feedback_batch(
        db,
        "tenant-pending",
        "csv",
        [{"external_id": "feedback-2", "rating": 4, "text": "Good coffee"}],
        True,
    )

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-pending")
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/insights/latest")
            assert response.status_code == 200
            assert response.json()["analysis_status"] == "awaiting_validated_data"
            assert response.json()["analysis"] is None
            assert db.query(AnalysisRun).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
