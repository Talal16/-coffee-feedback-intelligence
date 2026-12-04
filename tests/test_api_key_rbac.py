import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import get_db
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import APIKey, Tenant


def test_managed_api_keys_are_hashed_revocable_and_role_limited(monkeypatch):
    settings = Settings(
        app_env="production",
        cfi_tenant_api_keys="managed-tenant=bootstrap-owner-secret",
        cfi_rate_limit_secret="a-long-test-rate-limit-secret-123456",
        cfi_api_rate_limit_per_minute=500,
    )
    monkeypatch.setattr("cfi.api.dependencies.get_settings", lambda: settings)
    monkeypatch.setattr("cfi.services.rate_limit.get_settings", lambda: settings)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="managed-tenant", name="Managed Tenant"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            owner_headers = {"Authorization": "Bearer bootstrap-owner-secret"}
            created = client.post("/api/v1/api-keys", headers=owner_headers, json={
                "name": "Read only integration", "role": "viewer", "expires_in_days": 30,
            })
            assert created.status_code == 201
            secret = created.json()["api_key"]
            key_id = created.json()["id"]
            assert secret.startswith("cfi_")
            stored = db.query(APIKey).filter_by(id=key_id).one()
            assert stored.key_hash == hashlib.sha256(secret.encode()).hexdigest()
            assert secret not in stored.key_hash

            listed = client.get("/api/v1/api-keys", headers=owner_headers)
            assert listed.status_code == 200
            assert "api_key" not in listed.json()[0]
            assert "key_hash" not in listed.json()[0]

            viewer_headers = {"Authorization": f"Bearer {secret}"}
            assert client.get("/api/v1/feedback", headers=viewer_headers).status_code == 200
            assert client.get("/api/v1/governance/ai", headers=viewer_headers).status_code == 403
            denied = client.post("/api/v1/feedback", headers=viewer_headers, json={
                "source": "pos", "external_id": "receipt-viewer", "rating": 5, "text": "Nice",
            })
            assert denied.status_code == 403

            revoked = client.delete(f"/api/v1/api-keys/{key_id}", headers=owner_headers)
            assert revoked.status_code == 204
            assert client.get("/api/v1/feedback", headers=viewer_headers).status_code == 401
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_analyst_cannot_manage_catalog_or_api_keys(monkeypatch):
    settings = Settings(
        app_env="production",
        cfi_tenant_api_keys="analyst-tenant=bootstrap-owner-secret",
        cfi_rate_limit_secret="a-long-test-rate-limit-secret-123456",
        cfi_api_rate_limit_per_minute=500,
    )
    monkeypatch.setattr("cfi.api.dependencies.get_settings", lambda: settings)
    monkeypatch.setattr("cfi.services.rate_limit.get_settings", lambda: settings)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="analyst-tenant", name="Analyst Tenant"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            owner_headers = {"Authorization": "Bearer bootstrap-owner-secret"}
            created = client.post("/api/v1/api-keys", headers=owner_headers, json={
                "name": "Analyst", "role": "analyst",
            })
            assert created.status_code == 201
            analyst_headers = {"Authorization": f"Bearer {created.json()['api_key']}"}
            assert client.get("/api/v1/feedback", headers=analyst_headers).status_code == 200
            assert client.get("/api/v1/governance/ai", headers=analyst_headers).status_code == 403
            assert client.post("/api/v1/catalog/products", headers=analyst_headers, json={
                "name": "Espresso",
            }).status_code == 403
            assert client.get("/api/v1/api-keys", headers=analyst_headers).status_code == 403

            admin = client.post("/api/v1/api-keys", headers=owner_headers, json={
                "name": "Governance Admin", "role": "admin",
            })
            assert admin.status_code == 201
            admin_headers = {"Authorization": f"Bearer {admin.json()['api_key']}"}
            assert client.get("/api/v1/governance/ai", headers=admin_headers).status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
