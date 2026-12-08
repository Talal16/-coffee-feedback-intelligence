"""Analyst -> Data Analysis agent step: validated records only, claim types kept separate,
experiments left for the owner to set, language respected, no external processing."""
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback, Tenant
from cfi.db.session import get_db
from cfi.services.analyst_coordination import CLAIM_TYPES, coordinate_analysis


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="owner-a", name="Owner A"), Tenant(id="owner-b", name="Owner B")])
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


def _feedback(db, tenant, text, status, rating=4):
    db.add(Feedback(id=str(uuid.uuid4()), tenant_id=tenant, source="csv", text=text, rating=rating,
                    content_hash=uuid.uuid4().hex, quality_status=status))
    db.commit()


def test_only_validated_records_are_analysed_and_claims_are_typed():
    db, engine = _db()
    try:
        _feedback(db, "owner-a", "the coffee was cold and the wait was long", "validated")
        _feedback(db, "owner-a", "quarantined junk text about pastries", "quarantined")
        _feedback(db, "owner-b", "other owner coffee text", "validated")
        out = coordinate_analysis(db, "owner-a", "en")
        assert out["records_covered"] == 1
        assert out["external_processing"] is False
        assert all(c["type"] in CLAIM_TYPES for c in out["claims"])
        assert any(c["type"] == "hypothesis" for c in out["claims"])
        assert "pastries" not in out["summary"]
    finally:
        _close(db, engine)


def test_experiments_are_hypotheses_with_owner_fields_unset():
    db, engine = _db()
    try:
        _feedback(db, "owner-a", "cold coffee cold coffee service slow", "validated")
        out = coordinate_analysis(db, "owner-a", "en")
        assert out["proposed_experiments"]
        for exp in out["proposed_experiments"]:
            assert exp["claim_type"] == "hypothesis"
            assert exp["baseline"] is None and exp["target"] is None
            assert exp["owner"] is None and exp["window_days"] is None
            assert exp["requires_owner_approval"] is True
    finally:
        _close(db, engine)


def test_summary_follows_owner_language_and_empty_tenant_is_safe():
    db, engine = _db()
    try:
        with TestClient(app) as client:
            empty = client.post("/api/v1/analysis/coordinate", json={"language": "ar"}).json()
            assert empty["records_covered"] == 0 and empty["claims"] == [] and empty["proposed_experiments"] == []
            assert "لا توجد" in empty["summary"]

            client.put("/api/v1/settings/language", json={"language": "ar"})
            saved = client.post("/api/v1/analysis/coordinate", json={}).json()
            assert saved["language"] == "ar"

            assert client.post("/api/v1/analysis/coordinate", json={"language": "fr"}).status_code == 422
    finally:
        _close(db, engine)
