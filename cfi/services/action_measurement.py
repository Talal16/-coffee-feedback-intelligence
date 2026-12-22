"""Before and after measurement for one branch and one approved action.

Uses only validated feedback from the same branch, from every source (including QR). The change
point is the earliest time a task for that branch was marked done. The result is a correlation,
never a proven cause, and it needs enough feedback on both sides before it says anything.
"""
from collections import defaultdict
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


def _direction(delta: float) -> str:
    if delta > NO_CHANGE_BAND:
        return "improved"
    return "worse" if delta < -NO_CHANGE_BAND else "no_change"


def _rated_by_source(rows: list[Feedback]) -> dict[str, list[int]]:
    groups = defaultdict(list)
    for row in rows:
        if row.rating is not None:
            groups[row.source].append(row.rating)
    return groups


def _source_comparison(before: list[Feedback], after: list[Feedback], raw: float) -> dict:
    """Hold source shares at baseline. Never silently drop new or missing sources."""
    left, right = _rated_by_source(before), _rated_by_source(after)
    if left.keys() != right.keys():
        return {"reason": "different_sources", "fixed_mix_delta": None}
    if any(min(len(left[k]), len(right[k])) < MIN_RATINGS_PER_SIDE for k in left):
        return {"reason": "sparse_source", "fixed_mix_delta": None}
    total = sum(map(len, left.values()))
    adjusted = sum(
        len(scores) * sum(right[k]) / len(right[k]) - sum(scores)
        for k, scores in left.items()
    ) / total
    fixed = round(adjusted, 2)
    reason = "consistent" if _direction(raw) == _direction(fixed) else "direction_changed"
    return {"reason": reason, "fixed_mix_delta": fixed}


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
    # Compare before rounding the means for display, including for a single source.
    delta = round(sum(r.rating for r in after_rows if r.rating is not None) / after_n
                  - sum(r.rating for r in before_rows if r.rating is not None) / before_n, 2)
    comparison = _source_comparison(before_rows, after_rows, delta)
    status = _direction(delta) if comparison["reason"] == "consistent" else "review_source_mix"
    return {**base, "status": status, "delta_avg_rating": delta, "source_comparison": comparison}
