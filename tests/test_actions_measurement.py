"""Improvement actions: owner, due date, measurable baseline/target and recorded outcome.

Synthetic data only. Two tenants share one database; a foreign action ID must be denied.
"""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Issue, Tenant
from cfi.db.session import get_db


def _session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="act-a", name="Actions A"), Tenant(id="act-b", name="Actions B")])
    db.commit()
    return db


def test_measurable_action_lifecycle_and_tenant_isolation():
    db = _session()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("act-a")
    try:
        with TestClient(app) as client:
            base = {"title": "[SYNTHETIC] Reduce counter wait time", "owner": "Shift lead",
                    "due_at": "2027-01-31T00:00:00Z"}

            # Half-specified measurement is rejected.
            bad = client.post("/api/v1/issues", json={**base, "metric_name": "wait_minutes"})
            assert bad.status_code == 422

            # Decrease metric with a target above baseline is rejected.
            wrong_direction = client.post("/api/v1/issues", json={
                **base, "metric_name": "wait_minutes", "metric_direction": "decrease",
                "baseline_value": 8, "target_value": 10,
            })
            assert wrong_direction.status_code == 422

            created = client.post("/api/v1/issues", json={
                **base, "metric_name": "wait_minutes", "metric_direction": "decrease",
                "baseline_value": 8, "target_value": 5,
            })
            assert created.status_code == 201, created.text
            issue_id = created.json()["id"]
            assert created.json()["owner"] == "Shift lead"
            assert created.json()["baseline_value"] == 8
            assert created.json()["target_value"] == 5
            assert created.json()["outcome_value"] is None

            # Foreign tenant cannot record an outcome for this action.
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("act-b")
            assert client.patch(f"/api/v1/issues/{issue_id}", json={"outcome_value": 4}).status_code == 404
            db.refresh(db.get(Issue, issue_id))
            assert db.get(Issue, issue_id).outcome_value is None

            # Owner records the outcome; timestamp is set by the server.
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("act-a")
            recorded = client.patch(f"/api/v1/issues/{issue_id}", json={
                "outcome_value": 4.5, "outcome_note": "Measured over two weeks; correlation only.",
                "status": "resolved",
            })
            assert recorded.status_code == 200, recorded.text
            assert recorded.json()["outcome_value"] == 4.5
            assert recorded.json()["outcome_recorded_at"] is not None
            assert recorded.json()["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_outcome_requires_measurable_baseline_and_target():
    db = _session()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("act-a")
    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/issues", json={"title": "Plain action without metric"})
            assert created.status_code == 201
            response = client.patch(
                f"/api/v1/issues/{created.json()['id']}", json={"outcome_value": 1}
            )
            assert response.status_code == 422
            assert "baseline" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
        db.close()
