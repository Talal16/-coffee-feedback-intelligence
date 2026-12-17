"""Refresh already approved sources and summarize observed customer problems."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from cfi.db.models import ConnectorAccount, Feedback
from cfi.services import competitor_collection, connector_scheduler
from cfi.services.competitor_actions import STEPS
from cfi.services.competitor_analysis import compare
from cfi.services.competitor_topics import classify
from cfi.services.quality import validate_pending_feedback

MEASUREMENT_DAYS = 14
MIN_MEASUREMENT_SAMPLE = 10


def _business_collection(db: Session, tenant_id: str) -> list[dict]:
    outcomes = {result["provider"]: {key: value for key, value in result.items() if key != "tenant_id"}
                for result in connector_scheduler.run_due_syncs(db, tenant_id=tenant_id, limit=10)}
    return [outcomes.get(account.provider, {
        "provider": account.provider,
        "status": "already_checked" if account.status == "connected" and account.last_sync_at else "unavailable",
    }) for account in db.query(ConnectorAccount).filter_by(tenant_id=tenant_id, revoked_at=None)
        .order_by(ConnectorAccount.provider).all()]


def _build_problems(db: Session, tenant_id: str, comparison: dict, now: datetime) -> list[dict]:
    topics = sorted((topic for topic in comparison["topics"]
                     if topic["owner"]["status"] == "ok" and topic["owner"]["negative"] >= 3),
                    key=lambda topic: (-topic["owner"]["negative"], topic["topic"]))[:5]
    if not topics:
        return []
    observations = (db.query(Feedback.text, Feedback.rating)
                    .filter(Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated",
                            Feedback.occurred_at >= now - timedelta(days=MEASUREMENT_DAYS),
                            Feedback.occurred_at <= now))
    sample = 0
    negatives = dict.fromkeys((topic["topic"] for topic in topics), 0)
    for text, rating in observations.yield_per(250):
        sample += 1
        marks = classify(text or "", rating)
        for key in negatives:
            negatives[key] += marks.get(key) == -1
    problems = []
    for topic in topics:
        key = topic["topic"]
        step_ar, step_en = STEPS[key]
        rival_evidence = [{"name": rival["name"], "competitor_id": rival["id"], **evidence}
                          for rival in comparison["competitors"] for point in rival["strengths"]
                          if point["topic"] == key for evidence in point["evidence"]][:4]
        problems.append({
            "topic": key, "label": {"en": topic["label_en"], "ar": topic["label_ar"]},
            "complaints": topic["owner"]["negative"], "mentions": topic["owner"]["mentions"],
            "feedback_ids": topic["owner_complaint_ids"][:5], "competitor_evidence": rival_evidence,
            "proposed_change": {"ar": step_ar, "en": step_en},
            "measurement": {
                "window_days": MEASUREMENT_DAYS, "baseline_sample": sample,
                "baseline_complaints": negatives[key], "minimum_sample": MIN_MEASUREMENT_SAMPLE,
                "baseline_rate": round(100 * negatives[key] / sample, 1) if sample >= MIN_MEASUREMENT_SAMPLE else None,
            },
        })
    return problems


def run_research(db: Session, tenant_id: str) -> dict:
    business = _business_collection(db, tenant_id)
    competitors = competitor_collection.collect_approved_pages(db, tenant_id)
    quality = validate_pending_feedback(db, tenant_id)
    comparison = compare(db, tenant_id)
    now = datetime.now(timezone.utc)
    return {
        "finished_at": now.isoformat(), "business_collection": business, "competitor_collection": competitors,
        "validated_this_run": quality["accepted_count"],
        "business_sample": comparison["owner"]["opinions"],
        "competitor_samples": [{"name": c["name"], "opinions": c["opinions"]} for c in comparison["competitors"]],
        "analysis_days": comparison["window_days"],
        "problems": _build_problems(db, tenant_id, comparison, now),
    }
