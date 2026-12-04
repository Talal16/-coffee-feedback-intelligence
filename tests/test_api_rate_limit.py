from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import get_db, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant


def test_authenticated_api_is_rate_limited_per_tenant(monkeypatch):
    settings = Settings(
        app_env="development",
        cfi_tenant_api_keys="rate-limited=tenant-secret",
        cfi_rate_limit_secret="test-rate-limit-secret",
        cfi_api_rate_limit_per_minute=2,
    )
    monkeypatch.setattr("cfi.api.dependencies.get_settings", lambda: settings)
    monkeypatch.setattr("cfi.services.rate_limit.get_settings", lambda: settings)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="rate-limited", name="Rate Limited"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            headers = {"Authorization": "Bearer tenant-secret"}
            assert client.get("/api/v1/governance/ai", headers=headers).status_code == 200
            assert client.get("/api/v1/governance/ai", headers=headers).status_code == 200
            limited = client.get("/api/v1/governance/ai", headers=headers)
            assert limited.status_code == 429
            assert int(limited.headers["retry-after"]) > 0
    finally:
        app.dependency_overrides.clear()
        db.close()
