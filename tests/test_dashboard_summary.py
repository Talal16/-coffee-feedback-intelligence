from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import ActionTask, BusinessBranch, Feedback, Issue, Tenant
from cfi.db.session import get_db


def test_dashboard_summary_aggregates_only_current_tenant_validated_feedback():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    db.add_all([Tenant(id="tenant-a", name="A"), Tenant(id="tenant-b", name="B")])
    db.add(BusinessBranch(id="a-branch", tenant_id="tenant-a", name="Downtown"))
    now = datetime.now(timezone.utc)
    for ident, tenant, status, rating, branch in [
        ("a1", "tenant-a", "validated", 5, "a-branch"),
        ("a2", "tenant-a", "validated", 3, "a-branch"),
        ("ap", "tenant-a", "pending", 1, "a-branch"),
        ("b1", "tenant-b", "validated", 1, None),
    ]:
        db.add(Feedback(id=ident, tenant_id=tenant, source="synthetic", external_id=ident,
                        rating=rating, text="[SYNTHETIC DEMO] service quality", branch_id=branch,
                        occurred_at=now - timedelta(days=1), raw_payload={"external_id": ident},
                        content_hash=ident, quality_status=status))
    db.add(Issue(id="issue-a", tenant_id="tenant-a", title="Queue", status="open",
                 priority="high", evidence_ids=["a1"]))
    db.add(Issue(id="issue-b", tenant_id="tenant-b", title="Foreign", status="open",
                 priority="high", evidence_ids=["b1"]))
    db.add_all([
        ActionTask(id="task-a", tenant_id="tenant-a", issue_id="issue-a", title="Queue",
                   branch_id="a-branch", assigned_role="staff", status="todo"),
        ActionTask(id="task-b", tenant_id="tenant-b", issue_id="issue-b", title="Foreign",
                   branch_id="b-branch", assigned_role="staff", status="done"),
    ])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-a")
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/dashboard/summary?days=30")
            filtered = client.get("/api/v1/feedback", params={
                "branch_id": "a-branch", "quality_status": "validated", "q": "Service",
                "limit": 1, "offset": 1,
            })
            assert filtered.status_code == 200
            assert [row["id"] for row in filtered.json()] == ["a1"]
            assert client.get("/api/v1/feedback", params={"q": "%"}).json() == []
            local_record = client.get("/api/v1/feedback/a2")
            assert local_record.status_code == 200
            assert local_record.json()["id"] == "a2"
            assert "raw_payload" not in local_record.json()
            assert client.get("/api/v1/feedback/b1").status_code == 404
        assert response.status_code == 200
        result = response.json()
        assert result["metrics"]["feedback_total"] == 3
        assert result["metrics"]["validated_total"] == 2
        assert result["metrics"]["pending_total"] == 1
        assert result["metrics"]["average_rating"] == 4.0
        assert result["metrics"]["open_issues"] == 1
        assert result["tasks_by_status"] == {"todo": 1}
        assert result["branches"] == [{"branch_id": "a-branch", "branch_name": "Downtown",
                                        "feedback_count": 2, "average_rating": 4.0}]
        assert set(result["evidence_ids"]) == {"a1", "a2"}
        assert "b1" not in result["evidence_ids"]
        assert result["trend"][-2]["count"] == 2
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
