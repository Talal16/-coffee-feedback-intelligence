"""Growth: milestone prompts fire once per threshold, and the monthly summary uses stored counts only."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback, Tenant
from cfi.db.session import get_db
from cfi.services.growth import monthly_summary, pending_milestones


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="owner-a", name="A"), Tenant(id="owner-b", name="B")])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="viewer")
    return db, engine


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _feedback(db, tenant, n, when, rating=4):
    for i in range(n):
        db.add(Feedback(id=str(uuid4()), tenant_id=tenant, source="test", external_id=str(uuid4()),
                        rating=rating, text="x", raw_payload={}, content_hash=str(uuid4()),
                        occurred_at=when))
    db.commit()


def test_milestones_fire_once_and_are_per_owner():
    db, engine = _db()
    try:
        _feedback(db, "owner-a", 12, datetime(2026, 12, 2, tzinfo=timezone.utc))
        first = pending_milestones(db, "owner-a")
        assert first == {"feedback_total": 12, "new_milestones": [10]}
        assert pending_milestones(db, "owner-a")["new_milestones"] == []

        _feedback(db, "owner-a", 40, datetime(2026, 12, 2, tzinfo=timezone.utc))
        assert pending_milestones(db, "owner-a")["new_milestones"] == [50]

        # Owner B has no feedback, so nothing is reached and nothing is marked for them.
        assert pending_milestones(db, "owner-b") == {"feedback_total": 0, "new_milestones": []}
    finally:
        _close(db, engine)


def test_milestone_endpoint_reports_each_threshold_once():
    db, engine = _db()
    try:
        _feedback(db, "owner-a", 10, datetime(2026, 12, 2, tzinfo=timezone.utc))
        with TestClient(app) as client:
            assert client.get("/api/v1/growth/milestones").json()["new_milestones"] == [10]
            assert client.get("/api/v1/growth/milestones").json()["new_milestones"] == []
    finally:
        _close(db, engine)


def test_monthly_summary_uses_stored_counts_and_reports_empty_months_honestly():
    db, engine = _db()
    try:
        now = datetime(2026, 12, 10, tzinfo=timezone.utc)
        _feedback(db, "owner-a", 3, datetime(2026, 12, 1, tzinfo=timezone.utc), rating=5)
        _feedback(db, "owner-a", 2, datetime(2026, 11, 30, tzinfo=timezone.utc), rating=3)
        _feedback(db, "owner-b", 9, datetime(2026, 12, 1, tzinfo=timezone.utc), rating=1)

        summary = monthly_summary(db, "owner-a", now=now)
        assert summary["month"] == "2026-12"
        assert summary["this_month"] == {"count": 3, "average_rating": 5.0}
        assert summary["last_month"] == {"count": 2, "average_rating": 3.0}
        assert summary["has_data"] is True

        empty = monthly_summary(db, "owner-c-none", now=now)
        assert empty["this_month"] == {"count": 0, "average_rating": None}
        assert empty["has_data"] is False
    finally:
        _close(db, engine)


def test_monthly_summary_wraps_january_to_previous_december():
    db, engine = _db()
    try:
        now = datetime(2027, 1, 5, tzinfo=timezone.utc)
        _feedback(db, "owner-a", 1, datetime(2026, 12, 20, tzinfo=timezone.utc))
        summary = monthly_summary(db, "owner-a", now=now)
        assert summary["month"] == "2027-01"
        assert summary["last_month"]["count"] == 1
    finally:
        _close(db, engine)
