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

def test_run_collects_approved_sources_and_reports_evidence(monkeypatch):
    import json
    from datetime import datetime, timezone

    import httpx
    from cryptography.fernet import Fernet

    from cfi.services import competitor_collection, connector_scheduler
    from cfi.services.connector_config import set_config
    from cfi.services.connector_platform import record_verified_connection
    from cfi.services.features import set_feature

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(get_settings(), "cfi_tenant_api_keys", "research-a=owner-a,research-b=owner-b")
    monkeypatch.setattr(get_settings(), "cfi_connector_encryption_key", Fernet.generate_key().decode())

    def override_db():
        with factory() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, override_db)
    with factory() as db:
        db.add_all([Tenant(id="research-a", name="A"), Tenant(id="research-b", name="B")])
        db.commit()
        for tenant, spreadsheet in (("research-a", "a-sheet"), ("research-b", "b-sheet")):
            set_config(db, tenant_id=tenant, provider="google_sheets", enabled=True, client_id="client",
                       client_secret="synthetic-only", settings={"spreadsheet_id": spreadsheet, "range": "A1:C15"})
            record_verified_connection(db, tenant_id=tenant, provider="google_sheets", scopes=["read"],
                                       tokens={"access_token": "synthetic-only"},
                                       enabled_keys={"google_sheets"}, verified=True)
            set_feature(db, tenant, "connectors_sync", True)
        db.commit()

    business_calls = []
    page_calls = []

    def fetch_rows(settings, _token):
        business_calls.append(settings["spreadsheet_id"])
        return [{"external_id": f"sample-{n}", "rating": 2, "text": f"Slow service and a long wait, case {n}",
                 "occurred_at": datetime.now(timezone.utc).isoformat()} for n in range(12)]

    def fetch_page(request):
        page_calls.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        review = [{"@type": "Review", "reviewBody": f"Fast service, example {n}",
                   "reviewRating": {"ratingValue": 5}} for n in range(12)]
        return httpx.Response(200, text='<script type="application/ld+json">' + json.dumps(review) + '</script>')

    monkeypatch.setitem(connector_scheduler.FETCHERS, "google_sheets", fetch_rows)
    real_collect = competitor_collection.collect_source

    def collect_with_fixture(db, competitor, source):
        with httpx.Client(transport=httpx.MockTransport(fetch_page)) as transport:
            return real_collect(db, competitor, source, client=transport)

    monkeypatch.setattr(competitor_collection, "collect_source", collect_with_fixture)
    a = {"Authorization": "Bearer owner-a"}
    b = {"Authorization": "Bearer owner-b"}
    with TestClient(app) as client:
        for headers, domain in ((a, "market-a.example"), (b, "market-b.example")):
            rival = client.post("/api/v1/competitors", headers=headers, json={"name": domain}).json()
            saved = client.post(f"/api/v1/competitors/{rival['id']}/sources", headers=headers,
                                json={"url": f"https://{domain}/reviews", "terms_permit": True})
            assert saved.status_code == 201, saved.text
        response = client.post("/api/v1/settings/discovery/run", headers=a)
        assert response.status_code == 200, response.text
        run = response.json()["latest_run"]
        assert business_calls == ["a-sheet"]
        assert page_calls == ["https://market-a.example/robots.txt", "https://market-a.example/reviews"]
        assert run["business_collection"][0]["records_collected"] == 12
        assert run["competitor_collection"][0]["stored"] == 12
        assert run["business_sample"] == 12 and run["validated_this_run"] == 12
        speed = next(item for item in run["problems"] if item["topic"] == "speed")
        assert speed["measurement"]["baseline_rate"] == 100
        assert speed["feedback_ids"] and speed["competitor_evidence"]
        assert client.get("/api/v1/settings/discovery", headers=b).json()["latest_run"] is None
        assert client.get("/api/v1/settings/discovery", headers=a).json()["latest_run"] == run
        again = client.post("/api/v1/settings/discovery/run", headers=a).json()["latest_run"]
        assert again["competitor_collection"][0]["status"] == "already_checked"
        assert len(business_calls) == 1 and len(page_calls) == 2
    engine.dispose()
