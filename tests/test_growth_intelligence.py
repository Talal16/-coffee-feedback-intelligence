"""Rafiq Growth Intelligence: validated aggregate-only events, founder-only reporting, honest metrics."""
import hashlib
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.core.config import get_settings
from cfi.db.base import Base
from cfi.db.models import GrowthAccessLog, GrowthDailyCount, GrowthEventReceipt, Issue, Tenant
from cfi.db.session import get_db
from cfi.services import growth_intelligence as gi
from cfi.services.action_approval import decide_issue
from cfi.services.growth_schema import GrowthEvent, attribution_from_utm

TOKEN = "founder-test-token"
TODAY = datetime.now(timezone.utc).date()
ORIGIN = "https://rafiq.example"


def _event(name="landing_opened", **extra):
    # Reports cover completed UTC days, so sample events happened yesterday.
    when = datetime.now(timezone.utc) - timedelta(days=1)
    return {"event_name": name, "occurred_at": when.isoformat(), "event_id": str(uuid4()),
            "source_platform": "website", "product_id": "finance", **extra}


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("CFI_GROWTH_COLLECTION_ENABLED", "true")
    monkeypatch.setenv("CFI_GROWTH_FOUNDER_TOKEN_SHA256", hashlib.sha256(TOKEN.encode()).hexdigest())
    monkeypatch.setenv("CFI_GROWTH_MIN_COHORT", "5")
    monkeypatch.setenv("CFI_GROWTH_EVENTS_PER_MINUTE", "1000")
    monkeypatch.setenv("CFI_GROWTH_ALLOWED_ORIGINS", ORIGIN)
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app), db
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()
    get_settings.cache_clear()


def _post(client, *events):
    return client.post("/api/v1/growth-intelligence/events", json={"events": list(events)}, headers={"Origin": ORIGIN})


def _founder(client, path, token=TOKEN):
    return client.get(f"/api/v1/growth-intelligence/founder/{path}", headers={"Authorization": f"Bearer {token}"})


def test_collection_is_off_until_enabled(env, monkeypatch):
    client, db = env
    monkeypatch.setenv("CFI_GROWTH_COLLECTION_ENABLED", "false")
    get_settings.cache_clear()
    response = _post(client, _event())
    assert response.json() == {"recorded": 0, "duplicates": 0, "status": "collection_disabled"}
    assert db.query(GrowthDailyCount).count() == 0


def test_events_are_deduplicated_and_stored_only_as_daily_aggregates(env):
    client, db = env
    first = _event()
    assert _post(client, first, _event()).json() == {"recorded": 2, "duplicates": 0, "status": "ok"}
    assert _post(client, first).json()["duplicates"] == 1
    rows = db.query(GrowthDailyCount).all()
    assert len(rows) == 1 and rows[0].count == 2 and rows[0].day == (TODAY - timedelta(days=1)).isoformat()
    columns = set(GrowthDailyCount.__table__.columns.keys())
    assert not columns & {"event_id", "tenant_id", "ip", "user_id", "visitor_id", "text"}
    assert db.query(GrowthEventReceipt).count() == 2


@pytest.mark.parametrize("bad", [
    {"note": "free text is not accepted"},
    {"campaign_id": "Has Spaces"},
    {"source_platform": "myspace"},
    {"occurred_at": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()},
    {"event_id": "not-a-uuid"},
])
def test_invalid_or_free_text_payloads_are_rejected(env, bad):
    client, db = env
    assert _post(client, _event(**bad)).status_code == 422
    assert db.query(GrowthDailyCount).count() == 0


@pytest.mark.parametrize("name", ["install_confirmed", "feedback_analysis_completed", "outcome_verified",
                                  "research_completed"])
def test_a_page_cannot_claim_server_observed_outcomes(env, name):
    client, db = env
    assert _post(client, _event(name)).status_code == 422
    assert db.query(GrowthDailyCount).count() == 0


def test_rate_limit(env, monkeypatch):
    client, _ = env
    monkeypatch.setenv("CFI_GROWTH_EVENTS_PER_MINUTE", "2")
    get_settings.cache_clear()
    assert _post(client, _event()).status_code == 202
    assert _post(client, _event()).status_code == 202
    assert _post(client, _event()).status_code == 429


def test_founder_endpoints_require_the_token_and_are_audited(env):
    client, db = env
    assert client.get("/api/v1/growth-intelligence/founder/summary").status_code == 401
    assert _founder(client, "summary", token="wrong").status_code == 401
    assert _founder(client, "summary").status_code == 200
    outcomes = [(r.action, r.outcome) for r in db.query(GrowthAccessLog).order_by(GrowthAccessLog.id)]
    assert outcomes == [("summary", "denied"), ("summary", "denied"), ("summary", "allowed")]
    page = client.get("/api/v1/growth-intelligence/founder")
    assert page.status_code == 200 and "\"./founder/\"+path" in page.text and "localStorage" not in page.text


def test_small_segments_are_suppressed_and_clicks_are_not_installs(env):
    client, _ = env
    _post(client, *[_event("install_clicked") for _ in range(6)])
    _post(client, *[_event("landing_opened", distribution_channel="tiktok") for _ in range(2)])
    body = _founder(client, "summary").json()
    assert body["distribution"]["install_clicks"]["value"] == 6
    assert body["distribution"]["confirmed_installs"]["value"] is None
    assert body["overview"]["landing_views"] == {**body["overview"]["landing_views"], "value": None,
                                                 "suppressed": True}
    assert {"distribution_channel": "suppressed_small_segments", "count": None} in body["distribution"]["channels"]
    assert "Not people or users" in body["overview"]["landing_views"]["definition"]
    assert any(item["metric"] == "users_or_people" for item in body["unavailable"])


def test_insights_are_deterministic_and_carry_evidence(env):
    _, db = env
    for _ in range(10):
        gi.record_server_event(db, "research_accepted", source_platform="claude", product_id="rd")
    gi.record_server_event(db, "research_completed", source_platform="claude", product_id="rd")
    db.commit()
    found = gi.insights(db, TODAY - timedelta(days=1), TODAY)
    research = [i for i in found if i["metric"] == "research_completion_rate"]
    assert research and research[0]["sample_size"] == 10
    for key in ("metric", "period", "sample_size", "evidence", "coverage", "limitation", "suggested_next_action"):
        assert key in research[0]


def test_claims_only_for_supported_counts(env):
    _, db = env
    for _ in range(7):
        gi.record_server_event(db, "feedback_analysis_completed")
    for _ in range(3):
        gi.record_server_event(db, "outcome_verified", experiment_status="verified")
    db.commit()
    result = gi.claims(db, TODAY, TODAY)
    metrics = {c["metric"] for c in result["publishable"]}
    assert metrics == {"completed_analyses"}
    assert "7" in result["publishable"][0]["text_ar"]
    assert all("users" not in c["metric"] and "landing" not in c["metric"] for c in result["publishable"])


def test_server_hooks_record_real_events_but_skip_demo_tenants(env):
    _, db = env
    db.add_all([Tenant(id="cafe-a", name="A"), Tenant(id="demo-cafe", name="Demo")])
    real = Issue(id=str(uuid4()), tenant_id="cafe-a", title="t", approval_status="proposed")
    demo = Issue(id=str(uuid4()), tenant_id="demo-cafe", title="t", approval_status="proposed")
    db.add_all([real, demo])
    db.commit()
    decide_issue(db, real, "owner", "owner-1", approve=True)
    decide_issue(db, demo, "owner", "owner-1", approve=True)
    db.commit()
    rows = db.query(GrowthDailyCount).filter_by(event_name="action_approved").all()
    assert sum(r.count for r in rows) == 1


def test_server_hooks_do_nothing_when_disabled(env, monkeypatch):
    _, db = env
    monkeypatch.setenv("CFI_GROWTH_COLLECTION_ENABLED", "false")
    get_settings.cache_clear()
    assert gi.record_server_event(db, "action_approved") == "disabled"
    assert db.query(GrowthDailyCount).count() == 0


def test_retention_purges_receipts_aggregates_and_logs(env):
    _, db = env
    old = datetime.now(timezone.utc) - timedelta(days=800)
    db.add(GrowthEventReceipt(event_id=str(uuid4()), received_at=old))
    db.add(GrowthAccessLog(occurred_at=old, action="summary", outcome="allowed", detail={}))
    gi.record(db, GrowthEvent(**_event()))
    db.query(GrowthDailyCount).update({"day": (date.today() - timedelta(days=800)).isoformat()})
    db.commit()
    removed = gi.purge_expired(db)
    db.commit()
    assert removed == {"receipts": 1, "daily_counts": 1, "access_log": 1}
    assert db.query(GrowthEventReceipt).count() == 1  # the fresh receipt stays for its window


def test_utm_attribution():
    assert attribution_from_utm("IG", "Ramadan Launch 2027") == ("instagram", "ramadan-launch-2027")
    assert attribution_from_utm(None, None) == ("direct", "none")
    assert attribution_from_utm("someblog", "") == ("other", "none")


def test_schema_endpoint_documents_privacy_classes(env):
    client, _ = env
    body = client.get("/api/v1/growth-intelligence/schema").json()
    assert set(body["privacy"]) >= {"event_id", "campaign_id", "occurred_at"}
    assert "install_confirmed" not in body["client_events"]
    assert "RafiqGrowth" in client.get("/api/v1/growth-intelligence/client.js").text


def test_founder_page_carries_the_current_identity():
    from pathlib import Path

    from cfi.services.rafiq_identity_data import IDENTITY

    page = (Path(gi.__file__).resolve().parents[1] / "assets" / "growth" / "founder.html").read_text(encoding="utf-8")
    assert IDENTITY["headers"]["growth-intelligence"]["ar"] in page
    assert IDENTITY["signatures"]["growth-intelligence"]["ar"] in page
    assert IDENTITY["attribution"]["text"] in page and IDENTITY["attribution"]["url"] in page


# --- Hardening before enablement --------------------------------------------------------------------------------

def test_browser_events_need_a_listed_origin(env):
    client, db = env
    url = "/api/v1/growth-intelligence/events"
    assert client.post(url, json={"events": [_event()]}).status_code == 403
    assert client.post(url, json={"events": [_event()]}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert db.query(GrowthDailyCount).count() == 0


def test_daily_cap_per_client(env, monkeypatch):
    client, _ = env
    monkeypatch.setenv("CFI_GROWTH_EVENTS_PER_DAY", "3")
    get_settings.cache_clear()
    codes = [_post(client, _event()).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]


def test_pages_cannot_set_business_categories(env):
    client, db = env
    assert _post(client, _event("quick_win_selected", problem_category="staff")).status_code == 422
    assert _post(client, _event("quick_win_selected", industry_category="cafe")).status_code == 422
    assert db.query(GrowthDailyCount).count() == 0


def test_founder_endpoints_are_rate_limited(env):
    client, _ = env
    codes = [_founder(client, "summary", token="guess").status_code for _ in range(21)]
    assert codes[:20] == [401] * 20 and codes[20] == 429


def test_only_fixed_windows_ending_on_a_completed_day(env):
    client, _ = env
    assert _founder(client, "summary?days=8").status_code == 422
    body = _founder(client, "summary?days=7").json()
    assert body["period"]["end"] == (TODAY - timedelta(days=1)).isoformat()


def test_every_metric_says_what_it_counts_and_where_it_comes_from(env):
    client, _ = env
    metrics = _founder(client, "summary").json()["metrics"]
    for name, m in metrics.items():
        assert "not people, businesses or solved problems" in m["unit"], name
        assert m["source"].startswith(("browser-reported", "observed by the Rafiq server")), name
        assert m["definition"] and m["period"]
    assert metrics["landing_views"]["source"].startswith("browser-reported")
    assert metrics["verified_improvements"]["source"].startswith("observed by the Rafiq server")


def test_one_busy_business_cannot_fill_a_problem_segment(env):
    _, db = env
    for _ in range(20):  # 20 events, one business
        gi.record_server_event(db, "problem_identified", tenant_id="cafe-one", problem_category="staff")
    for n in range(5):  # 5 events from 5 businesses
        gi.record_server_event(db, "problem_identified", tenant_id=f"cafe-{n}", problem_category="service_speed")
    db.commit()
    rows = gi.summary(db, TODAY, TODAY)["business_problems"]["problem_categories"]
    assert {"problem_category": "service_speed", "count": 5} in rows
    assert all(r["problem_category"] != "staff" for r in rows)
    assert {"problem_category": "suppressed_small_segments", "count": None} in rows
    assert "cafe-one" not in str([c.__dict__ for c in db.query(gi.GrowthSegmentContributor).all()])


def test_complementary_suppression_hides_a_second_segment():
    rows = [type("R", (), {"event_name": "landing_opened", "distribution_channel": c, "count": n})()
            for c, n in (("instagram", 40), ("tiktok", 6), ("github", 2))]
    out = gi._by(rows, "distribution_channel", ("landing_opened",), 5)
    assert out == [{"distribution_channel": "instagram", "count": 40},
                   {"distribution_channel": "suppressed_small_segments", "count": None}]


def test_contributor_hash_needs_a_server_secret_outside_development(env, monkeypatch):
    _, db = env
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CFI_RATE_LIMIT_SECRET", "")
    get_settings.cache_clear()
    for n in range(6):
        gi.record_server_event(db, "problem_identified", tenant_id=f"c{n}", problem_category="staff")
    db.commit()
    assert db.query(gi.GrowthSegmentContributor).count() == 0
    rows = gi.summary(db, TODAY, TODAY)["business_problems"]["problem_categories"]
    assert all(r["problem_category"] != "staff" for r in rows)  # fails closed: suppressed


def test_summary_has_no_shared_state_between_calls(env):
    _, db = env
    assert not hasattr(gi, "_CONTRIBUTORS")
