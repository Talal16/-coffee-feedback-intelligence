"""Tenant-scoped, database-backed dashboard aggregates."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import ActionTask, BusinessBranch, Feedback, Issue
from cfi.db.session import get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(
    days: int = Query(30, ge=7, le=90),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    tenant_id = principal.tenant_id
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    feedback_query = db.query(Feedback).filter_by(tenant_id=tenant_id)
    status_counts = dict(
        db.query(Feedback.quality_status, func.count(Feedback.id))
        .filter_by(tenant_id=tenant_id).group_by(Feedback.quality_status).all()
    )
    total = sum(status_counts.values())
    validated_query = feedback_query.filter(Feedback.quality_status == "validated")
    rated = validated_query.filter(Feedback.rating.is_not(None))
    rating_avg = rated.with_entities(func.avg(Feedback.rating)).scalar()
    rating_count = rated.count()
    window_query = validated_query.filter(Feedback.occurred_at.between(start, now))

    daily_rows = (
        db.query(func.date(Feedback.occurred_at), func.count(Feedback.id), func.avg(Feedback.rating))
        .filter(Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated",
                Feedback.occurred_at.between(start, now))
        .group_by(func.date(Feedback.occurred_at)).all()
    )
    daily_map = {str(day): {"count": count, "average_rating": round(float(avg), 2) if avg is not None else None}
                 for day, count, avg in daily_rows}
    trend = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).date().isoformat()
        point = daily_map.get(day, {"count": 0, "average_rating": None})
        trend.append({"date": day, **point})

    branch_rows = (
        db.query(Feedback.branch_id, func.count(Feedback.id), func.avg(Feedback.rating))
        .filter(Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated",
                Feedback.occurred_at.between(start, now))
        .group_by(Feedback.branch_id).all()
    )
    branch_names = {b.id: b.name for b in db.query(BusinessBranch).filter_by(tenant_id=tenant_id).all()}
    branches = [{"branch_id": branch_id, "branch_name": branch_names.get(branch_id, "Unassigned"),
                 "feedback_count": count, "average_rating": round(float(avg), 2) if avg is not None else None}
                for branch_id, count, avg in branch_rows]
    branches.sort(key=lambda row: (-row["feedback_count"], row["branch_name"]))

    issues = db.query(Issue).filter_by(tenant_id=tenant_id).all()
    issue_status = defaultdict(int)
    for issue in issues:
        issue_status[issue.status] += 1
    due_now = datetime.now(timezone.utc).replace(tzinfo=None)
    overdue = sum(1 for issue in issues if issue.status not in {"resolved", "closed"}
                  and issue.approval_status != "rejected"
                  and issue.due_at is not None and issue.due_at.replace(tzinfo=None) < due_now)
    tasks_by_status = dict(db.query(ActionTask.status, func.count(ActionTask.id))
                           .filter_by(tenant_id=tenant_id).group_by(ActionTask.status).all())

    recent = (validated_query.order_by(Feedback.occurred_at.desc()).limit(8).all())
    terms = defaultdict(int)
    for row in window_query.with_entities(Feedback.text).yield_per(500):
        # Demo provenance tags are visible on records but are not customer-language signals.
        text_without_demo_marker = (row[0] or "").replace("[SYNTHETIC DEMO]", "")
        for token in text_without_demo_marker.lower().split():
            token = "".join(char for char in token if char.isalpha())
            if len(token) >= 4:
                terms[token] += 1

    return {
        "window_days": days,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metrics": {
            "feedback_total": total,
            "validated_total": status_counts.get("validated", 0),
            "pending_total": status_counts.get("pending", 0),
            "quarantined_total": status_counts.get("quarantined", 0),
            "average_rating": round(float(rating_avg), 2) if rating_avg is not None else None,
            "rated_count": rating_count,
            "window_feedback": window_query.count(),
            "open_issues": issue_status.get("open", 0),
            "overdue_issues": overdue,
        },
        "trend": trend,
        "branches": branches,
        "recurring_terms": [{"term": word, "count": count} for word, count in
                            sorted(terms.items(), key=lambda pair: (-pair[1], pair[0]))[:8]],
        "issues_by_status": dict(issue_status),
        "tasks_by_status": tasks_by_status,
        "recent_feedback": [{"id": row.id, "source": row.source, "rating": row.rating,
                             "text": row.text, "branch_id": row.branch_id,
                             "occurred_at": row.occurred_at.isoformat(), "quality_status": row.quality_status}
                            for row in recent],
        "evidence_ids": [row.id for row in recent],
    }
