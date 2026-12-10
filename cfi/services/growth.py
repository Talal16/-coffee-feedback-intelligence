"""Growth helpers: feedback milestones and a monthly summary built only from stored counts.

Nothing here invents numbers. A summary reports what is in the database for the period;
an empty period reports zero and says so. Milestone prompts fire once per threshold per owner.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.db.models import Feedback, TenantSetting

MILESTONES = (10, 50, 100, 500, 1000)
MILESTONE_KEY = "growth_milestones_seen"


def _seen(db: Session, tenant_id: str) -> set[int]:
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=MILESTONE_KEY).one_or_none()
    if row is None or not row.value:
        return set()
    return {int(x) for x in row.value.split(",") if x.strip().isdigit()}


def _store_seen(db: Session, tenant_id: str, seen: set[int]) -> None:
    value = ",".join(str(x) for x in sorted(seen))
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=MILESTONE_KEY).one_or_none()
    if row is None:
        try:
            with db.begin_nested():
                row = TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=MILESTONE_KEY, value=value)
                db.add(row)
                db.flush()
            return
        except IntegrityError:
            row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=MILESTONE_KEY).one()
    row.value = value
    row.updated_at = datetime.now(timezone.utc)


def feedback_total(db: Session, tenant_id: str) -> int:
    return db.query(func.count(Feedback.id)).filter(Feedback.tenant_id == tenant_id).scalar() or 0


def pending_milestones(db: Session, tenant_id: str) -> dict:
    """Return the milestones reached but not yet shown, and mark them as shown.

    Each threshold is reported exactly once, even if the owner reloads the dashboard.
    """
    total = feedback_total(db, tenant_id)
    seen = _seen(db, tenant_id)
    reached = [m for m in MILESTONES if total >= m]
    new = [m for m in reached if m not in seen]
    if new:
        _store_seen(db, tenant_id, seen | set(new))
        db.commit()
    return {"feedback_total": total, "new_milestones": new}


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _previous_month_start(now: datetime) -> datetime:
    first = _month_start(now)
    if first.month == 1:
        return first.replace(year=first.year - 1, month=12)
    return first.replace(month=first.month - 1)


def _period_stats(db: Session, tenant_id: str, start: datetime, end: datetime) -> dict:
    query = db.query(func.count(Feedback.id), func.avg(Feedback.rating)).filter(
        Feedback.tenant_id == tenant_id,
        Feedback.occurred_at >= start,
        Feedback.occurred_at < end,
    )
    count, avg = query.one()
    return {"count": int(count or 0), "average_rating": round(float(avg), 2) if avg is not None else None}


def monthly_summary(db: Session, tenant_id: str, now: datetime | None = None) -> dict:
    """Counts and average rating for this month and last month, from stored feedback only."""
    now = now or datetime.now(timezone.utc)
    this_start = _month_start(now)
    prev_start = _previous_month_start(now)
    this_stats = _period_stats(db, tenant_id, this_start, _next_month(this_start))
    prev_stats = _period_stats(db, tenant_id, prev_start, this_start)
    return {
        "month": this_start.strftime("%Y-%m"),
        "this_month": this_stats,
        "last_month": prev_stats,
        "has_data": this_stats["count"] > 0 or prev_stats["count"] > 0,
    }


def _next_month(start: datetime) -> datetime:
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


REGISTRY_KEY = "registry_opt_in"


def get_registry_opt_in(db: Session, tenant_id: str) -> bool:
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=REGISTRY_KEY).one_or_none()
    return row is not None and row.value == "yes"


def set_registry_opt_in(db: Session, tenant_id: str, opted_in: bool) -> bool:
    """Stores the owner's choice only. Nothing is sent anywhere by this setting."""
    value = "yes" if opted_in else "no"
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=REGISTRY_KEY).one_or_none()
    if row is None:
        try:
            with db.begin_nested():
                row = TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=REGISTRY_KEY, value=value)
                db.add(row)
                db.flush()
            return opted_in
        except IntegrityError:
            row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=REGISTRY_KEY).one()
    row.value = value
    row.updated_at = datetime.now(timezone.utc)
    return opted_in
