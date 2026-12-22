from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db


def test_public_qr_feedback_is_limited_per_ip_and_target(monkeypatch):
    monkeypatch.setattr("cfi.services.rate_limit.time", SimpleNamespace(time=lambda: 120))
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("qr-limit-tenant")
    try:
        with TestClient(app) as client:
            target = client.post(
                "/api/v1/qr/targets",
                json={"label": "Main counter"},
            ).json()
            url = f"/api/v1/public/qr/{target['token']}/feedback"
            for _ in range(5):
                response = client.post(url, json={"rating": 5, "text": "Good coffee"})
                assert response.status_code == 201
            limited = client.post(url, json={"rating": 4, "text": "Another review"})
            assert limited.status_code == 429
            assert limited.headers["retry-after"] == "60"
    finally:
        app.dependency_overrides.clear()
        db.close()
