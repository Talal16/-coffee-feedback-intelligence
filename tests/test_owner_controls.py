"""Owner controls: per-tenant feature switches, monitoring summary, setup checklist, and the
connector sync respecting the connectors_sync switch. Role enforcement for these routes is in
tests/test_role_matrix.py (real API keys).
"""
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import AuditEvent, ConnectorAccount, Tenant, WebhookDelivery
from cfi.db.session import get_db
from cfi.services.connector_scheduler import run_due_syncs
from cfi.services.features import get_features


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="Owner A"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="admin")
    return db, engine


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_defaults_and_toggle_are_per_owner_and_audited():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            features = {f["key"]: f for f in client.get("/api/v1/settings/features").json()["features"]}
            assert features["connectors_sync"]["enabled"] is False
            assert features["monitoring_alerts"]["enabled"] is True

            put = client.put("/api/v1/settings/features/connectors_sync", json={"enabled": True})
            assert put.status_code == 200
            assert get_features(db, "owner-a")["connectors_sync"] is True

            events = db.query(AuditEvent).filter_by(action="feature.updated").all()
            assert len(events) == 1 and events[0].event_metadata == {"enabled": True}

            assert client.put("/api/v1/settings/features/not_a_feature",
                              json={"enabled": True}).status_code == 404
    finally:
        _close(db, engine)


def test_monitoring_summary_alerts_follow_the_owner_switch():
    db, engine = _db()
    try:
        db.add(WebhookDelivery(
            id="d1", tenant_id="owner-a", endpoint_id="e1", event_id="ev1", event_type="order.created",
            payload={}, status="failed", attempts=8, max_attempts=8,
            available_at=datetime.now(timezone.utc),
        ))
        db.commit()
        with TestClient(app) as client:
            body = client.get("/api/v1/monitoring/summary").json()
            assert body["webhook_deliveries"] == {"failed": 1}
            assert {a["code"] for a in body["alerts"]} == {"webhook_deliveries_failed"}

            client.put("/api/v1/settings/features/monitoring_alerts", json={"enabled": False})
            assert client.get("/api/v1/monitoring/summary").json()["alerts"] == []
    finally:
        _close(db, engine)


def test_setup_status_lists_owner_actions():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            body = client.get("/api/v1/setup/status").json()
            assert "branches" in body["owner_actions"]
            assert "sync_enabled" in body["owner_actions"]
            assert body["connected_connectors"] == []
    finally:
        _close(db, engine)


def test_sync_is_skipped_while_owner_switch_is_off():
    db, engine = _db()
    try:
        db.add(ConnectorAccount(id="acc1", tenant_id="owner-a", provider="google_sheets",
                                status="connected", scopes=[], encrypted_tokens=""))
        db.commit()
        skipped = run_due_syncs(db, now=datetime.now(timezone.utc))
        assert skipped == [{"tenant_id": "owner-a", "provider": "google_sheets",
                            "status": "skipped", "reason": "feature_disabled"}]

        with TestClient(app) as client:
            client.put("/api/v1/settings/features/connectors_sync", json={"enabled": True})
        enabled = run_due_syncs(db, now=datetime.now(timezone.utc))
        assert enabled[0]["reason"] == "not_enabled_or_not_configured"
    finally:
        _close(db, engine)


def test_setup_steps_cover_language_products_consent_and_first_experiment():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            keys = [step["key"] for step in client.get("/api/v1/setup/status").json()["steps"]]
            assert keys == ["language", "branches", "products", "feedback_imported", "connector_ready",
                            "connector_connected", "sync_enabled", "ai_consent", "first_experiment"]
            body = client.get("/api/v1/setup/status").json()
            assert {"language", "products", "ai_consent", "first_experiment"} <= set(body["owner_actions"])
            client.put("/api/v1/settings/language", json={"language": "ar"})
            done = {s["key"]: s["done"] for s in client.get("/api/v1/setup/status").json()["steps"]}
            assert done["language"] is True
    finally:
        _close(db, engine)
