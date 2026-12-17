import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.base import Base
from cfi.db.models import APIKey, Tenant
from cfi.db.session import get_db


def test_discovery_report_has_tenant_scope_and_requires_evidence(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory.begin() as db:
        db.add_all([Tenant(id="owner-a", name="A"), Tenant(id="owner-b", name="B")])
        db.add(APIKey(id="viewer-key", tenant_id="owner-a", name="Viewer test key",
                      key_prefix="viewer", key_hash=hashlib.sha256(b"viewer-discovery-key").hexdigest(),
                      role="viewer"))

    def override_db():
        with factory() as db:
            yield db

    monkeypatch.setattr(get_settings(), "cfi_tenant_api_keys", "owner-a=discovery-key-a,owner-b=discovery-key-b")
    monkeypatch.setitem(app.dependency_overrides, get_db, override_db)
    assert get_tenant_principal not in app.dependency_overrides
    headers_a = {"Authorization": "Bearer discovery-key-a"}
    headers_b = {"Authorization": "Bearer discovery-key-b"}
    viewer = {"Authorization": "Bearer viewer-discovery-key"}
    report = {
        "business_name": "Sample business",
        "quality_goal": "Shorter pickup delays",
        "business_sources": [
            {"name": "Authorized export", "scope": "Local synthetic sample", "status": "confirmed"},
        ],
        "competitor_sources": [
            {"name": "Benchmark candidate", "scope": "Public service information", "status": "awaiting_permission"},
        ],
        "next_step": "Review staffing evidence",
    }
    path = "/api/v1/settings/discovery"
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=viewer).status_code == 403
        assert client.put(path, headers=viewer, json=report).status_code == 403
        assert client.get(path, headers=headers_a).json()["report"] is None
        assert client.put(path, headers=headers_a, json=report).status_code == 422
        report["business_sources"][0].update(checked_on="2026-12-17", reference="SYNTHETIC-RUN")
        stored = client.put(path, headers=headers_a, json=report)
        assert stored.status_code == 200, stored.text
        assert client.get(path, headers=headers_a).json()["report"]["business_name"] == "Sample business"
        assert client.get(path, headers=headers_b).json()["report"] is None
        report["next_step"] = "Collect a follow-up sample"
        assert client.put(path, headers=headers_a, json=report).json()["report"]["next_step"] == report["next_step"]
        exported = client.get("/api/v1/privacy/export", headers=headers_a)
        assert exported.json()["discovery_briefs"][0]["report"]["business_name"] == "Sample business"
        deleted = client.delete("/api/v1/privacy/data?confirm=true", headers=headers_a)
        assert deleted.json()["deleted_records"]["discovery_briefs"] == 1
    engine.dispose()
