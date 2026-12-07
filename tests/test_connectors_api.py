"""Owner integration API: admin-only, never returns the client secret or tokens."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from cryptography.fernet import Fernet

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant
from cfi.db.session import get_db

SECRET = "SYNTHETIC-CLIENT-SECRET-API"


def _run(role, monkeypatch, fn):
    settings = Settings(cfi_connector_encryption_key=Fernet.generate_key().decode())
    monkeypatch.setattr("cfi.services.connector_tokens.get_settings", lambda: settings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="conn-a", name="Connector A"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("conn-a", role=role)
    try:
        with TestClient(app) as client:
            return fn(client)
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


# Viewer/analyst denial is enforced by the central gate and covered by tests/test_role_matrix.py
# (which uses real managed keys). This file overrides the principal, so it tests handler behaviour.


def test_admin_sets_config_and_secret_is_never_returned(monkeypatch):
    def flow(client):
        put = client.put("/api/v1/connectors/google_sheets/config", json={
            "enabled": True, "client_id": "client-public", "client_secret": SECRET,
            "settings": {"spreadsheet_id": "SYNTHETIC_SHEET_ID_12345", "range": "Feedback!A1:D50"}})
        listing = client.get("/api/v1/connectors")
        return put, listing

    put, listing = _run("admin", monkeypatch, flow)
    assert put.status_code == 200
    assert put.json()["secret_set"] is True
    assert SECRET not in put.text
    assert SECRET not in listing.text
    sheets = next(c for c in listing.json()["connectors"] if c["provider"] == "google_sheets")
    assert sheets["enabled"] is True and sheets["client_id_set"] is True
    assert sheets["connection"] == {"status": "not_connected"}


def test_unknown_provider_is_404(monkeypatch):
    body = {"enabled": True, "client_id": "c"}
    status = _run("admin", monkeypatch,
                  lambda c: c.put("/api/v1/connectors/made_up/config", json=body)).status_code
    assert status == 404
