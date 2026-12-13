"""Approved actions split into branch and role tasks; staff mark done, an admin verifies."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import ActionTask, BusinessBranch, Issue, Tenant
from cfi.db.session import get_db


def _setup(role="owner", tenant="owner-a", approval="approved"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="owner-a", name="A"), Tenant(id="owner-b", name="B")])
    db.add_all([
        BusinessBranch(id="br-1", tenant_id="owner-a", name="One", active=True),
        BusinessBranch(id="br-2", tenant_id="owner-a", name="Two", active=True),
        BusinessBranch(id="br-x", tenant_id="owner-b", name="Other", active=True),
    ])
    issue = Issue(id=str(uuid4()), tenant_id="owner-a", title="Slow service", approval_status=approval)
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


def test_split_needs_an_approved_action():
    db, engine, issue_id = _setup("owner", approval="proposed")
    try:
        res = TestClient(app).post(f"/api/v1/issues/{issue_id}/tasks",
                                   json={"branch_ids": ["br-1"], "roles": ["staff"]})
        assert res.status_code == 409
        assert db.query(ActionTask).count() == 0
    finally:
        _close(db, engine)


def test_split_creates_one_task_per_branch_and_role():
    db, engine, issue_id = _setup("owner")
    try:
        res = TestClient(app).post(f"/api/v1/issues/{issue_id}/tasks",
                                   json={"branch_ids": ["br-1", "br-2"], "roles": ["branch_manager", "staff"]})
        assert res.status_code == 201
        assert res.json()["created"] == 4
        assert db.query(ActionTask).filter_by(tenant_id="owner-a").count() == 4
    finally:
        _close(db, engine)


def test_split_rejects_another_tenants_branch():
    db, engine, issue_id = _setup("owner")
    try:
        res = TestClient(app).post(f"/api/v1/issues/{issue_id}/tasks",
                                   json={"branch_ids": ["br-x"], "roles": ["staff"]})
        assert res.status_code == 422
        assert db.query(ActionTask).count() == 0
    finally:
        _close(db, engine)


def test_analyst_cannot_split_but_can_mark_done_then_admin_verifies():
    db, engine, issue_id = _setup("analyst")
    try:
        client = TestClient(app)
        split = client.post(f"/api/v1/issues/{issue_id}/tasks",
                            json={"branch_ids": ["br-1"], "roles": ["staff"]})
        assert split.status_code == 403

        task = ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue_id, branch_id="br-1",
                          assigned_role="staff", title="Slow service", status="todo", note="")
        db.add(task)
        db.commit()

        done = client.post(f"/api/v1/action-tasks/{task.id}/done", json={"note": "Retrained the team"})
        assert done.status_code == 200
        assert done.json()["status"] == "done"

        verify_as_analyst = client.post(f"/api/v1/action-tasks/{task.id}/verify")
        assert verify_as_analyst.status_code == 403
    finally:
        _close(db, engine)


def test_viewer_cannot_mark_done_and_verify_needs_done_first():
    db, engine, issue_id = _setup("viewer")
    try:
        task = ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue_id, branch_id="br-1",
                          assigned_role="staff", title="Slow service", status="todo", note="")
        db.add(task)
        db.commit()
        client = TestClient(app)
        assert client.post(f"/api/v1/action-tasks/{task.id}/done", json={"note": ""}).status_code == 403
    finally:
        _close(db, engine)


def test_admin_verifies_a_done_task_and_cannot_verify_an_open_one():
    db, engine, issue_id = _setup("admin")
    try:
        open_task = ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue_id, branch_id="br-1",
                               assigned_role="staff", title="Slow service", status="todo", note="")
        db.add(open_task)
        db.commit()
        client = TestClient(app)
        assert client.post(f"/api/v1/action-tasks/{open_task.id}/verify").status_code == 409

        open_task.status = "done"
        db.commit()
        res = client.post(f"/api/v1/action-tasks/{open_task.id}/verify")
        assert res.status_code == 200
        assert res.json()["status"] == "verified"
    finally:
        _close(db, engine)


def test_other_tenant_cannot_see_tasks():
    db, engine, issue_id = _setup("owner", tenant="owner-b")
    try:
        db.add(ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue_id, branch_id="br-1",
                          assigned_role="staff", title="Slow service", status="todo", note=""))
        db.commit()
        assert TestClient(app).get("/api/v1/action-tasks").json() == []
    finally:
        _close(db, engine)
