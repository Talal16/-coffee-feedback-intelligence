import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Tenant
from cfi.db.session import get_db
from cfi.services.ai_governance import consume_ai_request


def make_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def setup_client(db, tenant_id):
    def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal(tenant_id)
    return TestClient(app)


def test_ai_disabled_by_default_and_monthly_budget_enforced():
    db = make_db()
    db.add(Tenant(id="ai-a", name="A"))
    db.commit()
    client = setup_client(db, "ai-a")
    try:
        state = client.get("/api/v1/governance/ai")
        assert state.status_code == 200
        assert state.json()["enabled"] is False
        with pytest.raises(HTTPException) as denied:
            consume_ai_request(db, "ai-a")
        assert denied.value.status_code == 403

        enabled = client.put("/api/v1/governance/ai", json={"enabled": True, "monthly_request_limit": 1})
        assert enabled.status_code == 200
        assert consume_ai_request(db, "ai-a")["monthly_requests_used"] == 1
        with pytest.raises(HTTPException) as limited:
            consume_ai_request(db, "ai-a")
        assert limited.value.status_code == 429
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()


def test_ai_settings_are_tenant_scoped():
    db = make_db()
    db.add_all([Tenant(id="ai-a", name="A"), Tenant(id="ai-b", name="B")])
    db.commit()
    client = setup_client(db, "ai-a")
    try:
        assert client.put("/api/v1/governance/ai", json={"enabled": True, "monthly_request_limit": 7}).status_code == 200
        assert client.get("/api/v1/governance/ai").json()["monthly_request_limit"] == 7
        app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("ai-b")
        assert client.get("/api/v1/governance/ai").json()["enabled"] is False
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
