from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.db.base import Base


def test_readiness_reports_database_and_aggregate_queue_counts():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    from cfi.api.routes import health
    original = health.SessionLocal
    health.SessionLocal = lambda: db
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
            assert response.status_code == 200
            assert response.json()["status"] == "ready"
            assert response.json()["queue"] == {
                "analysis": {"pending": 0, "running": 0, "failed": 0},
                "webhooks": {"pending": 0, "delivering": 0, "retrying": 0, "succeeded": 0, "failed": 0},
            }
    finally:
        health.SessionLocal = original
        db.close()



def test_metrics_are_disabled_by_default(monkeypatch):
    from cfi.api.routes import health
    from cfi.core.config import Settings

    monkeypatch.setattr("cfi.api.routes.health.get_settings", lambda: Settings(cfi_metrics_enabled=False))
    with TestClient(app) as client:
        assert client.get("/api/v1/metrics").status_code == 404


def test_metrics_expose_only_aggregate_queue_counts(monkeypatch):
    from cfi.api.routes import health
    from cfi.core.config import Settings
    from cfi.db.models import AnalysisJob, Tenant, WebhookDelivery, WebhookEndpoint
    from uuid import uuid4

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="metrics-tenant", name="Metrics Tenant"))
    db.flush()
    endpoint = WebhookEndpoint(
        id=str(uuid4()), tenant_id="metrics-tenant", url="https://hooks.example.com",
        event_types=["order.created"], active=True,
    )
    db.add(endpoint)
    db.add(AnalysisJob(
        id=str(uuid4()), tenant_id="metrics-tenant", job_type="analysis.baseline",
        status="pending", dedupe_key="metrics-job", payload={}, attempts=0,
        max_attempts=5,
    ))
    db.add(WebhookDelivery(
        id=str(uuid4()), tenant_id="metrics-tenant", endpoint_id=endpoint.id,
        event_id=str(uuid4()), event_type="order.created", payload={},
        status="retrying", attempts=1, max_attempts=8,
    ))
    db.commit()
    original = health.SessionLocal
    health.SessionLocal = lambda: db
    monkeypatch.setattr("cfi.api.routes.health.get_settings", lambda: Settings(cfi_metrics_enabled=True))
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/metrics")
            assert response.status_code == 200
            assert 'cfi_analysis_jobs{status="pending"} 1' in response.text
            assert 'cfi_webhook_deliveries{status="retrying"} 1' in response.text
            assert "metrics-tenant" not in response.text
    finally:
        health.SessionLocal = original
        db.close()
        engine.dispose()
