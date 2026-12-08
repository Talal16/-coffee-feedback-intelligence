"""Closed loop for improvement actions: outcome verification is a correlation check, and external
communication is recorded but never sent until an owner or admin approves it."""
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Issue, OutreachRequest, Tenant
from cfi.db.session import get_db


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="owner-a", name="A"), Tenant(id="owner-b", name="B")])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="owner")
    return db, engine


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _issue(db, tenant, **kw):
    issue = Issue(id=str(uuid.uuid4()), tenant_id=tenant, title="Cold coffee", **kw)
    db.add(issue)
    db.commit()
    return issue


def test_verification_statuses_follow_direction_and_target():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            unmeasured = _issue(db, "owner-a")
            body = client.get(f"/api/v1/issues/{unmeasured.id}/verification").json()
            assert body["status"] == "not_measurable" and body["claim_type"] == "correlation"

            up = _issue(db, "owner-a", baseline_value=3.0, target_value=4.0, metric_direction="increase")
            assert client.get(f"/api/v1/issues/{up.id}/verification").json()["status"] == "awaiting_outcome"
            up.outcome_value = 4.2
            db.commit()
            assert client.get(f"/api/v1/issues/{up.id}/verification").json()["status"] == "target_met"
            up.outcome_value = 3.5
            db.commit()
            assert client.get(f"/api/v1/issues/{up.id}/verification").json()["status"] == "improved_target_not_met"
            up.outcome_value = 2.5
            db.commit()
            assert client.get(f"/api/v1/issues/{up.id}/verification").json()["status"] == "worse"

            down = _issue(db, "owner-a", baseline_value=10.0, target_value=5.0, metric_direction="decrease",
                          outcome_value=4.0)
            assert client.get(f"/api/v1/issues/{down.id}/verification").json()["status"] == "target_met"
    finally:
        _close(db, engine)


def test_outreach_is_recorded_pending_and_never_sent_until_approved():
    db, engine = _db()
    try:
        issue = _issue(db, "owner-a", baseline_value=3.0, target_value=4.0, metric_direction="increase")
        with TestClient(app) as client:
            created = client.post(f"/api/v1/issues/{issue.id}/outreach",
                                  json={"channel": "whatsapp", "message": "We fixed the coffee."})
            assert created.status_code == 201
            body = created.json()
            assert body["status"] == "pending" and body["sent"] is False
            req_id = body["id"]

            # An analyst cannot approve external contact.
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="analyst")
            assert client.post(f"/api/v1/outreach/{req_id}/decision", json={"approve": True}).status_code == 403

            # An owner approves; still not sent by CFI.
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="owner")
            approved = client.post(f"/api/v1/outreach/{req_id}/decision", json={"approve": True}).json()
            assert approved["status"] == "approved" and approved["sent"] is False

            # A decided request cannot be changed.
            assert client.post(f"/api/v1/outreach/{req_id}/decision", json={"approve": False}).status_code == 409
            assert db.get(OutreachRequest, req_id).status == "approved"
    finally:
        _close(db, engine)


def test_other_tenants_cannot_see_or_request_outreach_on_an_issue():
    db, engine = _db()
    try:
        foreign = _issue(db, "owner-b")
        with TestClient(app) as client:
            assert client.get(f"/api/v1/issues/{foreign.id}/verification").status_code == 404
            assert client.post(f"/api/v1/issues/{foreign.id}/outreach",
                               json={"channel": "email", "message": "hi"}).status_code == 404
    finally:
        _close(db, engine)


def test_api_direction_values_are_accepted_by_verification():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/issues", json={
                "title": "Cold coffee", "baseline_value": 3.0, "target_value": 4.0,
                "metric_name": "rating", "metric_direction": "increase"})
            assert created.status_code == 201
            body = client.get(f"/api/v1/issues/{created.json()['id']}/verification").json()
            assert body["status"] == "awaiting_outcome"
    finally:
        _close(db, engine)
