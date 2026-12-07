"""Role matrix checks for the central API authorization gate.

The matrix is enforced in cfi/api/dependencies.py::_authorize_request. Each role is a
managed API key created by the bootstrap owner. Denied calls must return 403; allowed
calls must not return 403 (body validation errors are acceptable for allowed calls).
"""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import get_db
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant


BOOTSTRAP = "role-matrix-owner-secret"

# (method, path, minimum role that is allowed)
MATRIX = [
    ("GET", "/api/v1/feedback", "viewer"),
    ("GET", "/api/v1/api-keys", "admin"),
    ("GET", "/api/v1/governance/ai", "admin"),
    ("GET", "/api/v1/webhooks/endpoints", "admin"),
    ("GET", "/api/v1/privacy/export", "admin"),
    ("POST", "/api/v1/feedback", "analyst"),
    ("POST", "/api/v1/catalog/branches", "admin"),
    ("PATCH", "/api/v1/catalog/branches/missing-branch", "admin"),
    ("PUT", "/api/v1/governance/ai", "admin"),
    ("POST", "/api/v1/api-keys", "admin"),
    ("DELETE", "/api/v1/privacy/data", "owner"),
    ("GET", "/api/v1/connectors", "admin"),
    ("PUT", "/api/v1/connectors/google_sheets/config", "admin"),
    ("POST", "/api/v1/connectors/google_business_profile/authorize", "admin"),
    ("GET", "/api/v1/settings/features", "admin"),
    ("PUT", "/api/v1/settings/features/connectors_sync", "admin"),
    ("GET", "/api/v1/monitoring/summary", "admin"),
]

RANK = {"viewer": 0, "analyst": 1, "admin": 2, "owner": 3}


def test_each_role_is_allowed_or_denied_exactly_per_matrix(monkeypatch):
    settings = Settings(
        app_env="production",
        cfi_tenant_api_keys=f"matrix-tenant={BOOTSTRAP}",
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
    db.add(Tenant(id="matrix-tenant", name="Matrix Tenant"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            owner = {"Authorization": f"Bearer {BOOTSTRAP}"}
            secrets = {"owner": BOOTSTRAP}
            for role in ("viewer", "analyst", "admin"):
                created = client.post("/api/v1/api-keys", headers=owner, json={
                    "name": f"matrix {role}", "role": role, "expires_in_days": 30,
                })
                assert created.status_code == 201, created.text
                secrets[role] = created.json()["api_key"]

            for role, secret in secrets.items():
                headers = {"Authorization": f"Bearer {secret}"}
                for method, path, minimum in MATRIX:
                    response = client.request(method, path, headers=headers, json={})
                    allowed = RANK[role] >= RANK[minimum]
                    if allowed:
                        assert response.status_code != 403, (role, method, path, response.text)
                    else:
                        assert response.status_code == 403, (role, method, path, response.status_code)
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
