"""Before and after measurement for one branch and one approved action.

Uses only validated feedback from the same branch, from every source (including QR). The change
point is the earliest time a task for that branch was marked done. The result is a correlation,
never a proven cause, and it needs enough feedback on both sides before it says anything.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from cfi.db.models import ActionTask, Feedback

MIN_RATINGS_PER_SIDE = 10
NO_CHANGE_BAND = 0.2
CLAIM_NOTE = "Recorded change only; this is a correlation with the action, not a proven cause."


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _average(rows: list[Feedback]) -> tuple[int, float | None]:
    ratings = [r.rating for r in rows if r.rating is not None]
    if not ratings:
        return 0, None
    return len(ratings), round(sum(ratings) / len(ratings), 2)


def measure_branch(db: Session, tenant_id: str, issue_id: str, branch_id: str,
                   window_days: int = 14) -> dict:
    base = {"claim_type": "correlation", "issue_id": issue_id, "branch_id": branch_id,
            "window_days": window_days, "note": CLAIM_NOTE}
    done_times = [
        _as_utc(t.done_at) for t in db.query(ActionTask).filter_by(
            tenant_id=tenant_id, issue_id=issue_id, branch_id=branch_id).all()
        if t.done_at is not None
    ]
    if not done_times:
        return {**base, "status": "not_started", "before": None, "after": None}
    change_at = min(done_times)
    window = timedelta(days=window_days)
    start_before, end_after = change_at - window, change_at + window

    rows = db.query(Feedback).filter(
        Feedback.tenant_id == tenant_id,
        Feedback.branch_id == branch_id,
        Feedback.quality_status == "validated",
        Feedback.occurred_at >= start_before,
        Feedback.occurred_at < end_after,
    ).all()
    before_rows = [r for r in rows if _as_utc(r.occurred_at) < change_at]
    after_rows = [r for r in rows if _as_utc(r.occurred_at) >= change_at]
    before_n, before_avg = _average(before_rows)
    after_n, after_avg = _average(after_rows)
    base.update({"change_at": change_at.isoformat(),
                 "before": {"count": len(before_rows), "rated_count": before_n, "avg_rating": before_avg},
                 "after": {"count": len(after_rows), "rated_count": after_n, "avg_rating": after_avg}})

    if (min(before_n, after_n) < MIN_RATINGS_PER_SIDE
            or before_avg is None or after_avg is None):
        return {**base, "status": "insufficient_data"}
    delta = round(after_avg - before_avg, 2)
    if delta > NO_CHANGE_BAND:
        status = "improved"
    elif delta < -NO_CHANGE_BAND:
        status = "worse"
    else:
        status = "no_change"
    return {**base, "status": status, "delta_avg_rating": delta}
