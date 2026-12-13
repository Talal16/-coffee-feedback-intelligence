"""Improvement actions (issues) need the owner's approval before they become work."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Issue, Tenant
from cfi.db.session import get_db


def _setup(role="owner", tenant="owner-a"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="A"))
    db.add(Tenant(id="owner-b", name="B"))
    issue = Issue(id=str(uuid4()), tenant_id="owner-a", title="Slow service at branch one")
    db.add(issue)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal(tenant, role=role)
    return db, engine, issue.id


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_new_issue_starts_proposed_and_owner_approves_once():
    db, engine, issue_id = _setup("owner")
    try:
        client = TestClient(app)
        issue = db.get(Issue, issue_id)
        assert issue.approval_status == "proposed"

        res = client.post(f"/api/v1/issues/{issue_id}/approval", json={"approve": True})
        assert res.status_code == 200
        assert res.json()["approval_status"] == "approved"

        again = client.post(f"/api/v1/issues/{issue_id}/approval", json={"approve": False})
        assert again.status_code == 409
        assert db.get(Issue, issue_id).approval_status == "approved"
    finally:
        _close(db, engine)


def test_admin_cannot_approve_and_status_is_unchanged():
    db, engine, issue_id = _setup("admin")
    try:
        client = TestClient(app)
        res = client.post(f"/api/v1/issues/{issue_id}/approval", json={"approve": True})
        assert res.status_code == 403
        assert db.get(Issue, issue_id).approval_status == "proposed"
    finally:
        _close(db, engine)


def test_patch_cannot_set_approval_status():
    db, engine, issue_id = _setup("owner")
    try:
        client = TestClient(app)
        res = client.patch(f"/api/v1/issues/{issue_id}", json={"approval_status": "approved"})
        assert res.status_code == 200
        assert db.get(Issue, issue_id).approval_status == "proposed"
    finally:
        _close(db, engine)


def test_other_tenant_cannot_see_or_decide_issue():
    db, engine, issue_id = _setup("owner", tenant="owner-b")
    try:
        client = TestClient(app)
        res = client.post(f"/api/v1/issues/{issue_id}/approval", json={"approve": True})
        assert res.status_code == 404
        assert db.get(Issue, issue_id).approval_status == "proposed"
    finally:
        _close(db, engine)
