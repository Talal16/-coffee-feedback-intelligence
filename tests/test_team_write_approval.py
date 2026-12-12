"""Team write requests: stored as pending data by role, decided once by the owner, never executed."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import AuditEvent, Feedback, Tenant, WhatsAppContact, WhatsAppTeamRequest
from cfi.db.session import get_db
from cfi.services import team_whatsapp as team

NOW = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="A"))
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


def _member(db, role, phone, verified=True, active=True):
    c = WhatsAppContact(id=str(uuid4()), tenant_id="owner-a", phone_e164=phone, display_name="M",
                        kind="team", team_role=role, opt_in_status="none", opt_in_source="",
                        created_at=NOW, verified_at=NOW if verified else None, team_active=active)
    db.add(c)
    db.commit()
    return c


def _patch(monkeypatch):
    monkeypatch.setattr(team, "get_settings", lambda: Settings(whatsapp_app_secret="s"))


def test_analyst_request_is_stored_pending_and_runs_nothing(monkeypatch):
    _patch(monkeypatch)
    db, engine = _db()
    try:
        m = _member(db, "analyst", "+201100000001")
        reply = team.handle_team_message(db, "owner-a", m, "request add oat milk to the menu", now=NOW)
        assert reply == team.REQUEST_SAVED_TEXT
        rows = db.query(WhatsAppTeamRequest).all()
        assert len(rows) == 1 and rows[0].status == "pending" and rows[0].body == "add oat milk to the menu"
        assert db.query(Feedback).count() == 0  # nothing else touched
    finally:
        _close(db, engine)


def test_arabic_prefix_and_length_cap(monkeypatch):
    _patch(monkeypatch)
    db, engine = _db()
    try:
        m = _member(db, "admin", "+201100000002")
        team.handle_team_message(db, "owner-a", m, "طلب تغيير ساعات العمل", now=NOW)
        team.handle_team_message(db, "owner-a", m, "request " + "x" * 900, now=NOW)
        bodies = sorted(r.body for r in db.query(WhatsAppTeamRequest).all())
        assert "تغيير ساعات العمل" in bodies
        assert max(len(b) for b in bodies) == team.MAX_REQUEST_CHARS
    finally:
        _close(db, engine)


def test_viewer_cannot_create_requests_and_stopped_member_cannot_either(monkeypatch):
    _patch(monkeypatch)
    db, engine = _db()
    try:
        viewer = _member(db, "viewer", "+201100000003")
        assert team.handle_team_message(db, "owner-a", viewer, "request refund", now=NOW) == team.DENIED_TEXT
        stopped = _member(db, "analyst", "+201100000004", active=False)
        assert team.handle_team_message(db, "owner-a", stopped, "request refund", now=NOW) == team.STOPPED_TEXT
        assert db.query(WhatsAppTeamRequest).count() == 0
    finally:
        _close(db, engine)


def test_only_owner_decides_and_each_request_is_decided_once(monkeypatch):
    _patch(monkeypatch)
    db, engine = _db()
    try:
        m = _member(db, "analyst", "+201100000005")
        team.handle_team_message(db, "owner-a", m, "request add dessert", now=NOW)
        db.commit()  # the webhook commits the same way
        req_id = db.query(WhatsAppTeamRequest).one().id
        with TestClient(app) as client:
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="admin")
            assert client.post(f"/api/v1/whatsapp/team-requests/{req_id}/decision",
                               json={"approve": True}).status_code == 403
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="owner")
            ok = client.post(f"/api/v1/whatsapp/team-requests/{req_id}/decision", json={"approve": True})
            assert ok.status_code == 200 and ok.json()["status"] == "approved"
            again = client.post(f"/api/v1/whatsapp/team-requests/{req_id}/decision", json={"approve": False})
            assert again.status_code == 409 and again.json()["detail"] == "already_decided"
            assert client.post("/api/v1/whatsapp/team-requests/missing/decision",
                               json={"approve": True}).status_code == 404
        assert db.query(AuditEvent).filter_by(action="team_whatsapp.request_decided").count() == 1
    finally:
        _close(db, engine)


def test_admin_lists_requests_and_viewer_cannot(monkeypatch):
    _patch(monkeypatch)
    db, engine = _db()
    try:
        m = _member(db, "analyst", "+201100000006")
        team.handle_team_message(db, "owner-a", m, "request ship it", now=NOW)
        with TestClient(app) as client:
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="admin")
            items = client.get("/api/v1/whatsapp/team-requests").json()["items"]
            assert len(items) == 1 and items[0]["status"] == "pending"
            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="viewer")
            assert client.get("/api/v1/whatsapp/team-requests").status_code == 403
    finally:
        _close(db, engine)
