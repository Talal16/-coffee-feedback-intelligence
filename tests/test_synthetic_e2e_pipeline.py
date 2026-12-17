"""End-to-end pipeline test with clearly labeled SYNTHETIC demo data only.

Flow: CSV import -> quality validation -> enqueued analysis job -> worker execution ->
latest insights -> issue creation with evidence -> issue resolution. Every record in
tests/fixtures/synthetic_demo_feedback.csv is marked [SYNTHETIC DEMO]. No real customer
reviews or PII are used.
"""
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import AnalysisJob, AnalysisRun, Feedback, Tenant
from cfi.db.session import get_db
from cfi.worker import process_one

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_demo_feedback.csv"
TENANT = "synthetic-demo-tenant"


def test_synthetic_pipeline_import_to_dashboard_and_issue_lifecycle(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    db.add(Tenant(id=TENANT, name="Synthetic Demo Tenant"))
    db.commit()

    def override_db():
        yield db

    monkeypatch.setattr("cfi.worker.SessionLocal", factory)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal(TENANT)
    try:
        with TestClient(app) as client:
            # 1. Import (explicit permission confirmation is required).
            csv_bytes = FIXTURE.read_bytes()
            imported = client.post(
                "/api/v1/imports/csv?permissions_verified=true",
                files={"file": ("synthetic_demo_feedback.csv", csv_bytes, "text/csv")},
            )
            assert imported.status_code == 200, imported.text
            assert imported.json()["records_received"] == 4
            assert imported.json()["records_collected"] == 4
            rows = db.query(Feedback).filter_by(tenant_id=TENANT).all()
            assert len(rows) == 4
            assert all(row.quality_status == "pending" for row in rows)
            assert all("SYNTHETIC DEMO" in row.text for row in rows)
            # Lineage: source ID and raw payload are preserved.
            assert {row.raw_payload["external_id"] for row in rows} == {
                f"SYNTHETIC-DEMO-000{i}" for i in range(1, 5)
            }

            # 2. Quality validation enqueues the baseline analysis job.
            quality = client.post("/api/v1/quality/validate")
            assert quality.status_code == 200, quality.text
            assert quality.json()["accepted_count"] == 4
            job_info = quality.json()["analysis_job"]
            assert job_info is not None
            db.expire_all()
            assert all(r.quality_status == "validated" for r in db.query(Feedback).filter_by(tenant_id=TENANT))

            # 3. Worker executes the job against the same database.
            assert process_one("synthetic-e2e-worker") is True
            check = factory()
            job = check.get(AnalysisJob, job_info["job_id"])
            assert job.status == "completed"
            run = check.query(AnalysisRun).filter_by(tenant_id=TENANT).one()
            assert run.records_covered == 4
            check.close()

            # 4. Dashboard reads the latest insights built from validated records only.
            insights = client.get("/api/v1/insights/latest")
            assert insights.status_code == 200, insights.text
            body = insights.json()
            assert body["analysis_status"] == "fresh"
            assert body["analysis"]["records_covered"] == 4
            assert "synthetic" not in {term["term"] for term in body["analysis"].get("frequent_terms", [])}
            assert "demo" not in {term["term"] for term in body["analysis"].get("frequent_terms", [])}
            # Every finding must cite validated feedback IDs from this tenant (evidence linkage).
            validated_ids = {r.id for r in db.query(Feedback).filter_by(tenant_id=TENANT)}
            cited = set(body["analysis"].get("evidence_ids", []))
            assert cited, "analysis must expose evidence IDs"
            assert cited <= validated_ids

            # 5. Issue with evidence from this tenant's feedback, then resolve it.
            evidence_ids = [r.id for r in db.query(Feedback).filter_by(tenant_id=TENANT).limit(2)]
            created = client.post("/api/v1/issues", json={
                "title": "[SYNTHETIC DEMO] Counter queue length",
                "status": "open",
                "priority": "medium",
                "evidence_ids": evidence_ids,
            })
            assert created.status_code == 201, created.text
            issue_id = created.json()["id"]
            assert created.json()["evidence_ids"] == evidence_ids

            resolved = client.patch(f"/api/v1/issues/{issue_id}", json={"status": "resolved"})
            assert resolved.status_code == 200, resolved.text
            assert resolved.json()["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
