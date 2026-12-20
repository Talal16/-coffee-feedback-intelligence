"""Rafiq Growth Intelligence: collection, aggregate storage, founder reporting, insights and verified claims.

Pipeline: event -> schema validation -> dedup (short-lived receipt) -> aggregate daily counter. No raw event
is stored. Nothing here reads customer feedback text or tenant records, and no tenant id is written.
"""
from __future__ import annotations

import hashlib
import hmac
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import (
    GrowthAccessLog, GrowthDailyCount, GrowthEventReceipt, GrowthRateBucket, GrowthSegmentContributor,
)
from cfi.services.growth_schema import CLIENT_EVENTS, GrowthEvent

DIMENSIONS = ("event_name", "source_platform", "distribution_channel", "campaign_id", "product_id", "skill_id",
              "event_status", "problem_category", "industry_category", "research_category", "experiment_status",
              "language", "identity_version", "package_version")


# Dimensions that describe a business. A segment is shown only when enough distinct businesses contributed to it,
# not just enough events: one busy business can produce many events in one category.
BUSINESS_DIMENSIONS = ("problem_category", "industry_category", "research_category", "experiment_status")


class RateLimited(Exception):
    pass


def enabled() -> bool:
    return get_settings().cfi_growth_collection_enabled


def _upsert(db: Session, table, values: dict, index: str, set_: dict):
    dialect = db.get_bind().dialect.name
    insert = postgres_insert if dialect == "postgresql" else sqlite_insert
    statement = insert(table).values(**values).on_conflict_do_update(index_elements=[index], set_=set_)
    db.execute(statement)


def record(db: Session, event: GrowthEvent, origin: str = "server") -> str:
    """Record one validated event. Returns 'recorded', 'duplicate' or 'disabled'. The caller commits.

    origin='client' means the event came from a browser on a Rafiq-owned page; only CLIENT_EVENTS are accepted
    from there, so a page cannot claim an installation, a completed analysis or a verified outcome.
    """
    if not enabled():
        return "disabled"
    if origin == "client" and event.event_name not in CLIENT_EVENTS:
        raise ValueError(f"{event.event_name} can only be recorded by a server-side integration")
    if origin == "client" and any(getattr(event, d) != "none" for d in BUSINESS_DIMENSIONS):
        raise ValueError("business categories can only be recorded by a server-side integration")
    if db.get(GrowthEventReceipt, event.event_id) is not None:
        return "duplicate"
    try:
        with db.begin_nested():
            db.add(GrowthEventReceipt(event_id=event.event_id, received_at=datetime.now(timezone.utc)))
            db.flush()
    except IntegrityError:  # the same event arrived twice at the same moment
        return "duplicate"
    dims = {name: getattr(event, name) for name in DIMENSIONS}
    day = event.occurred_at.astimezone(timezone.utc).date().isoformat()
    key = hashlib.sha256("|".join([day, *dims.values()]).encode()).hexdigest()
    table = GrowthDailyCount.__table__
    db.flush()
    _upsert(db, table, {"dimension_key": key, "day": day, **dims, "count": 1,
                        "updated_at": datetime.now(timezone.utc)},
            "dimension_key", {"count": table.c.count + 1, "updated_at": datetime.now(timezone.utc)})
    return "recorded"


def is_demo_tenant(tenant_id: str | None) -> bool:
    return bool(tenant_id) and (tenant_id == "demo-cafe" or tenant_id.startswith("demo-"))


def _contributor(db: Session, event: GrowthEvent, tenant_id: str) -> None:
    """Remember, per month, that one (pseudonymous) business contributed to a business-dimension segment.

    The hash uses a key that changes every month, so the same business cannot be linked across months, and the
    rows are purged with the aggregates. No tenant id is stored.
    """
    month = event.occurred_at.astimezone(timezone.utc).strftime("%Y-%m")
    settings = get_settings()
    secret = settings.cfi_rate_limit_secret or (
        "cfi-development-rate-limit-only" if settings.app_env == "development" else "")
    if not secret:
        return  # without a server secret the hash could be guessed: record nothing, segments stay suppressed
    contributor = hmac.new(secret.encode(), f"contributor:{month}:{tenant_id}".encode(), hashlib.sha256).hexdigest()
    table = GrowthSegmentContributor.__table__
    for dimension in BUSINESS_DIMENSIONS:
        value = getattr(event, dimension)
        if value == "none":
            continue
        key = hashlib.sha256(f"{month}|{dimension}|{value}|{contributor}".encode()).hexdigest()
        _upsert(db, table, {"row_key": key, "month": month, "dimension": dimension, "value": value,
                            "contributor": contributor}, "row_key", {"month": month})


def record_server_event(db: Session, event_name: str, source_platform: str = "workspace",
                        product_id: str = "feedback-intelligence", tenant_id: str | None = None,
                        **dimensions) -> str:
    """Record an event that Rafiq's own server observed. Never raises into the business workflow.

    tenant_id is used only to skip synthetic demo tenants; it is never stored.
    """
    if not enabled():
        return "disabled"
    if is_demo_tenant(tenant_id):
        return "skipped_demo"
    try:
        event = GrowthEvent(event_name=event_name, occurred_at=datetime.now(timezone.utc),
                            event_id=str(uuid4()), source_platform=source_platform, product_id=product_id,
                            **dimensions)
        with db.begin_nested():
            outcome = record(db, event, origin="server")
            if outcome == "recorded" and tenant_id:
                _contributor(db, event, tenant_id)
            return outcome
    except Exception:  # analytics must never break the owner's workflow
        return "failed"


def consume_rate_limit(db: Session, client_address: str, scope: str = "growth", limit: int | None = None,
                       window: str = "minute") -> None:
    settings = get_settings()
    secret = settings.cfi_rate_limit_secret or (
        "cfi-development-rate-limit-only" if settings.app_env == "development" else "")
    if not secret:
        raise RuntimeError("CFI_RATE_LIMIT_SECRET must be configured outside development")
    now = datetime.now(timezone.utc)
    minute = now.strftime("%Y%m%d" if window == "day" else "%Y%m%d%H%M")
    key = hmac.new(secret.encode(), f"{scope}:{minute}:{client_address}".encode(), hashlib.sha256).hexdigest()
    table = GrowthRateBucket.__table__
    db.execute(delete(table).where(table.c.updated_at < now - timedelta(days=1)))
    _upsert(db, table, {"bucket_key": key, "request_count": 1, "updated_at": now}, "bucket_key",
            {"request_count": table.c.request_count + 1, "updated_at": now})
    count = db.execute(select(table.c.request_count).where(table.c.bucket_key == key)).scalar_one()
    if count > (limit or settings.cfi_growth_events_per_minute):
        raise RateLimited()


def purge_expired(db: Session, now: datetime | None = None) -> dict:
    """Enforce retention. The caller commits."""
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    receipts = db.execute(delete(GrowthEventReceipt.__table__).where(
        GrowthEventReceipt.__table__.c.received_at < now - timedelta(days=settings.cfi_growth_receipt_retention_days)))
    cutoff = (now - timedelta(days=settings.cfi_growth_aggregate_retention_days)).date().isoformat()
    counts = db.execute(delete(GrowthDailyCount.__table__).where(GrowthDailyCount.__table__.c.day < cutoff))
    db.execute(delete(GrowthSegmentContributor.__table__).where(GrowthSegmentContributor.__table__.c.month < cutoff[:7]))
    logs = db.execute(delete(GrowthAccessLog.__table__).where(
        GrowthAccessLog.__table__.c.occurred_at < now - timedelta(days=settings.cfi_growth_access_log_retention_days)))
    return {"receipts": receipts.rowcount, "daily_counts": counts.rowcount, "access_log": logs.rowcount}


def log_access(db: Session, action: str, outcome: str, detail: dict | None = None) -> None:
    db.add(GrowthAccessLog(occurred_at=datetime.now(timezone.utc), action=action, outcome=outcome,
                           detail=detail or {}))


def founder_token_ok(token: str | None) -> bool:
    expected = get_settings().cfi_growth_founder_token_sha256.strip().lower()
    if not expected or not token:
        return False
    return hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), expected)


# --- Reporting -------------------------------------------------------------------------------------------------

UNIT = "events (not people, businesses or solved problems)"
BROWSER = "browser-reported on Rafiq pages; can be inflated by repeated visits or automated requests"
SERVER = "observed by the Rafiq server (workspace API or MCP server); synthetic demo businesses excluded"
METRICS = {
    "landing_views": {"events": ("landing_opened",), "kind": "confirmed", "source": BROWSER, "unit": UNIT,
                      "definition": "Observed page-view events on Rafiq-owned pages. Not people or users."},
    "install_clicks": {"events": ("install_clicked",), "kind": "confirmed", "source": BROWSER, "unit": UNIT,
                       "definition": "Clicks on installation links. Not installations."},
    "confirmed_installs": {"events": ("install_confirmed",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                           "definition": "Installations confirmed by a platform or Rafiq's installer."},
    "activations": {"events": ("activation_completed",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                    "definition": "First completed Rafiq workflow after installation."},
    "completed_analyses": {"events": ("feedback_analysis_completed",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                           "definition": "Feedback analysis operations that completed."},
    "completed_research": {"events": ("research_completed",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                           "definition": "Completed R&D workflows, not R&D suggestions or plans."},
    "selected_solutions": {"events": ("quick_win_selected", "research_solution_selected"), "kind": "confirmed", "source": BROWSER + " / " + SERVER, "unit": UNIT,
                           "definition": "Solutions an owner selected. Not implemented solutions."},
    "approved_actions": {"events": ("action_approved",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                         "definition": "Improvement actions the owner approved."},
    "completed_actions": {"events": ("action_completed",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                          "definition": "Improvement actions marked complete. Not verified improvements."},
    "verified_improvements": {"events": ("outcome_verified",), "kind": "confirmed", "source": SERVER, "unit": UNIT,
                              "definition": "Measured outcomes that met their target (a correlation, not a "
                                            "proven cause)."},
}

UNAVAILABLE = [
    {"metric": "users_or_people", "reason": "No visitor or user identifiers are collected by design."},
    {"metric": "marketplace_installs", "reason": "No host reports installations to Rafiq today."},
    {"metric": "text_only_skill_usage", "reason": "A skill file in ChatGPT, Claude, Codex or Antigravity cannot "
                                                  "send telemetry by itself."},
    {"metric": "revenue_or_profit_impact", "reason": "No verified financial outcome data is collected."},
]

CLAIMS = {
    "completed_analyses": "تم تنفيذ {n} تحليل باستخدام رفيق خلال الفترة من {start} إلى {end}.",
    "completed_research": "تم إكمال {n} جلسة بحث علمي باستخدام رفيق خلال الفترة من {start} إلى {end}.",
    "selected_solutions": "اختار أصحاب الأعمال {n} إجراء تحسين خلال الفترة من {start} إلى {end}.",
    "verified_improvements": "تم التحقق من تحسن مؤشرات الأداء في {n} تجربة خلال الفترة من {start} إلى {end}.",
}
NOT_ALLOWED = [
    "Do not say Rafiq 'solved' problems: count suggestions, selections and verified outcomes separately.",
    "Do not claim profit or revenue increases: no verified financial evidence is collected.",
    "Do not turn page views or clicks into users, customers or installs.",
]


def _rows(db: Session, start: date, end: date) -> list[GrowthDailyCount]:
    return (db.query(GrowthDailyCount)
            .filter(GrowthDailyCount.day >= start.isoformat(), GrowthDailyCount.day <= end.isoformat()).all())


def _sum(rows, events) -> int:
    return sum(r.count for r in rows if r.event_name in events)


def _value(n: int, min_cohort: int) -> dict:
    return {"value": n, "suppressed": False} if n >= min_cohort else {"value": None, "suppressed": True}


def _by(rows, dimension: str, events, min_cohort: int, contributors: dict | None = None) -> list[dict]:
    """One-dimension breakdown with suppression.

    - a segment needs at least min_cohort events;
    - a business dimension also needs at least min_cohort distinct businesses in one month of the period;
    - complementary suppression: if the hidden remainder is non-zero but below min_cohort, the next-smallest shown
      segment is hidden too, so a single small segment cannot be worked out by subtraction from the shown ones.
    """
    totals: dict[str, int] = defaultdict(int)
    for r in rows:
        if r.event_name in events:
            totals[getattr(r, dimension)] += r.count
    totals.pop("none", None)
    # Business dimensions without contributor data are suppressed (fail closed).
    distinct = (contributors or {}).get(dimension, {}) if dimension in BUSINESS_DIMENSIONS else None
    ok = sorted(((k, v) for k, v in totals.items()
                 if v >= min_cohort and (distinct is None or distinct.get(k, 0) >= min_cohort)), key=lambda kv: -kv[1])
    hidden = sum(totals.values()) - sum(v for _, v in ok)
    while ok and 0 < hidden < min_cohort:
        hidden += ok.pop()[1]
    shown = [{dimension: k, "count": v} for k, v in ok]
    return shown + ([{dimension: "suppressed_small_segments", "count": None}] if hidden else [])


def _load_contributors(db: Session, start: date, end: date) -> dict:
    """Max distinct businesses per (dimension, value) over the months in the period (a lower bound)."""
    table = GrowthSegmentContributor.__table__
    rows = db.execute(select(table.c.month, table.c.dimension, table.c.value, func.count())
                      .where(table.c.month >= start.isoformat()[:7], table.c.month <= end.isoformat()[:7])
                      .group_by(table.c.month, table.c.dimension, table.c.value)).all()
    best: dict = defaultdict(dict)
    for _, dimension, value, n in rows:
        best[dimension][value] = max(best[dimension].get(value, 0), n)
    return dict(best)


def _rate(num: int, den: int, min_cohort: int) -> float | None:
    return round(num / den, 3) if den >= min_cohort else None


def coverage(rows) -> dict:
    platforms = sorted({r.source_platform for r in rows})
    return {"source_platforms_reporting": platforms,
            "note": "Counts cover only Rafiq-owned pages and Rafiq server integrations that reported events. "
                    "Usage inside text-only skills is not observed."}


def summary(db: Session, start: date, end: date) -> dict:
    min_cohort = get_settings().cfi_growth_min_cohort
    rows = _rows(db, start, end)
    contributors = _load_contributors(db, start, end)
    period = {"start": start.isoformat(), "end": end.isoformat(), "timezone": "UTC"}
    metrics = {name: {**_value(_sum(rows, spec["events"]), min_cohort), "definition": spec["definition"],
                      "kind": spec["kind"], "source": spec["source"], "unit": spec["unit"], "period": period}
               for name, spec in METRICS.items()}
    funnel = []
    for platform in sorted({r.source_platform for r in rows}):
        subset = [r for r in rows if r.source_platform == platform]
        landing, clicks = _sum(subset, ("landing_opened",)), _sum(subset, ("install_clicked",))
        confirmed, active = _sum(subset, ("install_confirmed",)), _sum(subset, ("activation_completed",))
        funnel.append({"source_platform": platform, "landing_views": _value(landing, min_cohort)["value"],
                       "install_clicks": _value(clicks, min_cohort)["value"],
                       "confirmed_installs": _value(confirmed, min_cohort)["value"],
                       "activations": _value(active, min_cohort)["value"],
                       "click_rate": _rate(clicks, landing, min_cohort),
                       "activation_per_click": _rate(active, clicks, min_cohort)})
    skills = []
    for skill in sorted({r.skill_id for r in rows if r.skill_id != "none"}):
        subset = [r for r in rows if r.skill_id == skill]
        invoked = _sum(subset, ("skill_invoked",))
        done = sum(r.count for r in subset if r.event_status == "ok" and r.event_name.endswith("_completed"))
        failed = sum(r.count for r in subset if r.event_status == "failed" or r.event_name.endswith("_failed"))
        skills.append({"skill_id": skill, "invoked": _value(invoked, min_cohort)["value"],
                       "completion_rate": _rate(done, done + failed, min_cohort),
                       "failure_rate": _rate(failed, done + failed, min_cohort)})
    research_events = ("research_offered", "research_accepted", "research_started", "research_completed",
                       "research_failed", "research_source_verified")
    return {
        "period": period, "min_cohort": min_cohort, "coverage": coverage(rows),
        "overview": {k: metrics[k] for k in ("landing_views", "activations", "completed_analyses",
                                             "completed_research", "selected_solutions", "verified_improvements")},
        "distribution": {
            "funnel_by_platform": funnel,
            "campaigns": _by(rows, "campaign_id", ("landing_opened", "install_clicked"), min_cohort, contributors),
            "channels": _by(rows, "distribution_channel", ("landing_opened",), min_cohort, contributors),
            "install_clicks": metrics["install_clicks"], "confirmed_installs": metrics["confirmed_installs"],
        },
        "skills": {"by_skill": skills,
                   "most_selected": _by(rows, "skill_id", ("quick_win_selected", "research_solution_selected"),
                                        min_cohort)},
        "business_problems": {
            "problem_categories": _by(rows, "problem_category", ("problem_identified",), min_cohort, contributors),
            "industries": _by(rows, "industry_category", ("feedback_analysis_completed",), min_cohort, contributors),
            "research_demand": _by(rows, "research_category", ("research_offered", "research_accepted"),
                                   min_cohort),
            "selected_solution_categories": _by(rows, "problem_category",
                                                ("quick_win_selected", "research_solution_selected"), min_cohort, contributors),
        },
        "research": {
            **{e: _value(_sum(rows, (e,)), min_cohort)["value"] for e in research_events},
            "experiments": _by(rows, "experiment_status", ("measurement_started", "outcome_verified"), min_cohort, contributors),
        },
        "product_feedback": {
            "positive": _value(_sum(rows, ("result_feedback_positive",)), min_cohort)["value"],
            "negative": _value(_sum(rows, ("result_feedback_negative",)), min_cohort)["value"],
            "failures": _by(rows, "event_name", tuple({r.event_name for r in rows if r.event_status == "failed"
                                                      or r.event_name.endswith("_failed")}), min_cohort, contributors),
            "abandonment": _by(rows, "skill_id", ("workflow_abandoned",), min_cohort, contributors),
        },
        "metrics": metrics,
        "unavailable": UNAVAILABLE,
    }


def _insight(metric, period, n, evidence, limitation, action, cov):
    return {"metric": metric, "period": period, "sample_size": n, "evidence": evidence, "coverage": cov,
            "limitation": limitation, "suggested_next_action": action}


def insights(db: Session, start: date, end: date) -> list[dict]:
    """Deterministic rules over aggregates. Each rule needs at least min_cohort events in its denominator."""
    min_cohort = get_settings().cfi_growth_min_cohort
    rows = _rows(db, start, end)
    period = {"start": start.isoformat(), "end": end.isoformat()}
    cov = coverage(rows)["note"]
    out = []
    accepted, completed = _sum(rows, ("research_accepted",)), _sum(rows, ("research_completed",))
    if accepted >= min_cohort and completed / accepted < 0.3:
        out.append(_insight("research_completion_rate", period, accepted,
                            f"{completed} completed of {accepted} accepted R&D requests",
                            "Completion may happen outside observed surfaces.",
                            "Review where R&D sessions stop and shorten the first research step.", cov))
    for platform in sorted({r.source_platform for r in rows}):
        subset = [r for r in rows if r.source_platform == platform]
        clicks, active = _sum(subset, ("install_clicked",)), _sum(subset, ("activation_completed",))
        if clicks >= min_cohort and active / clicks < 0.1:
            out.append(_insight("activation_per_install_click", period, clicks,
                                f"{platform}: {active} activations after {clicks} install clicks",
                                "Clicks are not installs; activations outside observed surfaces are missing.",
                                f"Test the {platform} installation steps in a fresh session.", cov))
    rates = {}
    for lang in ("ar", "en"):
        subset = [r for r in rows if r.language == lang]
        done, failed = _sum(subset, ("feedback_analysis_completed",)), _sum(subset, ("feedback_analysis_failed",))
        if done + failed >= min_cohort:
            rates[lang] = (failed / (done + failed), done + failed)
    if len(rates) == 2 and rates["ar"][0] - rates["en"][0] >= 0.1:
        out.append(_insight("analysis_failure_rate_by_language", period, rates["ar"][1] + rates["en"][1],
                            f"Arabic {rates['ar'][0]:.0%} vs English {rates['en'][0]:.0%} failed analyses",
                            "Failure categories are not broken down further.",
                            "Re-run the Arabic analysis fixtures and inspect the failing step.", cov))
    for item in _by(rows, "skill_id", ("workflow_abandoned",), min_cohort):
        if item["count"]:
            out.append(_insight("workflow_abandoned", period, item["count"],
                                f"{item['count']} abandoned workflows in {item['skill_id']}",
                                "Abandonment shows behaviour, not dissatisfaction.",
                                f"Review the steps of {item['skill_id']} for friction.", cov))
    feedback = defaultdict(lambda: [0, 0])
    for r in rows:
        if r.event_name in ("result_feedback_positive", "result_feedback_negative"):
            feedback[r.skill_id][0 if r.event_name.endswith("positive") else 1] += r.count
    total_pos = sum(v[0] for v in feedback.values())
    total = sum(sum(v) for v in feedback.values())
    if total >= min_cohort:
        overall = total_pos / total
        for skill, (pos, neg) in sorted(feedback.items()):
            n = pos + neg
            if n >= min_cohort and overall - pos / n >= 0.15:
                out.append(_insight("usefulness_by_skill", period, n,
                                    f"{skill}: {pos / n:.0%} useful vs {overall:.0%} overall",
                                    "Only people who chose to answer are counted.",
                                    f"Review recent {skill} outputs for clarity and actionability.", cov))
    return out


def claims(db: Session, start: date, end: date) -> dict:
    min_cohort = get_settings().cfi_growth_min_cohort
    rows = _rows(db, start, end)
    period = {"start": start.isoformat(), "end": end.isoformat(), "timezone": "UTC"}
    publishable = []
    for metric, template in CLAIMS.items():
        n = _sum(rows, METRICS[metric]["events"])
        if n >= min_cohort:
            publishable.append({"metric": metric, "text_ar": template.format(n=n, start=start, end=end),
                                "value": n, "period": period, "denominator": "count of events (no denominator)",
                                "definition": METRICS[metric]["definition"], "coverage": coverage(rows)["note"]})
    return {"period": period, "publishable": publishable, "not_allowed": NOT_ALLOWED,
            "note": "Demo or synthetic data must never be published as customer results."}


def total_events(db: Session) -> int:
    return db.query(func.coalesce(func.sum(GrowthDailyCount.count), 0)).scalar() or 0
