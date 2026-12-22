"""The synthetic demo seed runs the whole loop and its role keys work against the real API."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.db.base import Base
from cfi.db.models import ActionTask, FeedbackCase, FeedbackMessage, Feedback, Issue, TenantBrandAsset
from cfi.db.session import get_db
from cfi.services import customer_thread, demo_seed
from cfi.services.competitor_actions import suggest_actions
from cfi.services.competitor_analysis import compare
from cfi.services.competitors import list_records


@pytest.fixture()
def seeded():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    result = demo_seed.seed(db)
    yield db, result
    db.close()
    engine.dispose()


def test_seed_runs_the_whole_loop(seeded):
    db, result = seeded
    tenant = result.tenant_id
    rows = db.query(Feedback).filter_by(tenant_id=tenant).all()
    assert {r.source for r in rows} == {"qr", "google_reviews_sample", "whatsapp"}
    assert {r.branch_id for r in rows} == {"zamalek", "maadi"}
    assert all(r.quality_status == "validated" for r in rows)
    assert all(r.external_id.startswith("SYNTHETIC-DEMO-") and r.raw_payload.get("synthetic_demo") for r in rows)

    completed = db.get(Issue, result.issues["completed"])
    assert completed.approval_status == "approved" and completed.status == "resolved"
    tasks = db.query(ActionTask).filter_by(issue_id=completed.id).all()
    assert len(tasks) == 4 and {t.status for t in tasks} == {"verified"}
    assert set(result.measurement) == {"zamalek", "maadi"}
    for measurement in result.measurement.values():
        assert measurement["delta_avg_rating"] > 0
        assert measurement["status"] == "review_source_mix"
        assert measurement["source_comparison"] == {"reason": "sparse_source", "fixed_mix_delta": None}
    assert completed.outcome_value > completed.baseline_value

    case = db.get(FeedbackCase, result.follow_case_id)
    assert case.status == "resolved" and case.fixed_notified_at is not None
    bodies = [m.body for m in db.query(FeedbackMessage).filter_by(case_id=case.id, author="rafiq")]
    assert bodies == [customer_thread.FIXED_MESSAGE]

    open_tasks = db.query(ActionTask).filter_by(issue_id=result.issues["open_tasks"]).all()
    assert open_tasks and {t.status for t in open_tasks} == {"todo"}
    assert db.get(Issue, result.issues["proposed"]).approval_status == "proposed"
    assert db.get(TenantBrandAsset, (tenant, "logo_raster")) is not None


def test_seed_shows_a_fictional_competitor_comparison(seeded):
    db, result = seeded
    rows = list_records(db, result.tenant_id)
    assert sorted(r.status for r in rows) == ["confirmed", "confirmed", "suggested"]
    assert all("demo" in r.name and all(u.startswith("https://example.com/") for u in r.evidence_links) for r in rows)
    data = compare(db, result.tenant_id)
    assert data["status"] == "ok" and [g["topic"] for g in data["gaps"]] == ["parking"]
    assert {"speed", "wifi"} <= {x["topic"] for x in data["competitor_better"]}
    assert data["owner_better"]
    actions = suggest_actions(db, result.tenant_id)["actions"]
    assert 2 <= len(actions) <= 5 and all(a["state"] == "suggested" for a in actions)


def test_seed_refuses_an_existing_tenant(seeded):
    db, _ = seeded
    with pytest.raises(demo_seed.DemoExists):
        demo_seed.seed(db)


def test_role_keys_work_and_the_customer_sees_the_fixed_notice(seeded):
    db, result = seeded
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            def auth(label):
                return {"Authorization": f"Bearer {result.keys[label]}"}

            # Staff sees and completes an open task; staff cannot approve actions.
            tasks = client.get("/api/v1/action-tasks", headers=auth("staff")).json()
            todo = next(t for t in tasks if t["status"] == "todo")
            assert client.post(f"/api/v1/action-tasks/{todo['id']}/done", json={"note": "done"},
                               headers=auth("staff")).status_code == 200
            proposed = result.issues["proposed"]
            assert client.post(f"/api/v1/issues/{proposed}/approval", json={"approve": True},
                               headers=auth("staff")).status_code == 403
            assert client.post(f"/api/v1/issues/{proposed}/approval", json={"approve": True},
                               headers=auth("branch_manager")).status_code == 403
            assert client.post(f"/api/v1/issues/{proposed}/approval", json={"approve": True},
                               headers=auth("owner")).status_code == 200

            # The customer device with the follow receipt sees the case resolved with Rafiq's notice.
            token = result.qr_tokens["zamalek"]
            history = client.post(f"/api/v1/public/qr/{token}/history",
                                  json={"receipts": [result.follow_receipt]}).json()["items"]
            assert [c["status"] for c in history] == ["resolved"]
    finally:
        app.dependency_overrides.clear()
