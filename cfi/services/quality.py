"""Quality gate. No sentiment, themes, recommendations, or LLM calls."""
from sqlalchemy.orm import Session
from cfi.db.models import Feedback


def validate_pending_feedback(db: Session, tenant_id: str) -> dict:
    rows = db.query(Feedback).filter_by(tenant_id=tenant_id, quality_status="pending").all()
    accepted, quarantined = [], []
    for row in rows:
        reasons = []
        if not row.source:
            reasons.append("missing_source")
        if not row.text and row.rating is None:
            reasons.append("empty_feedback")
        if row.rating is not None and not 1 <= row.rating <= 5:
            reasons.append("rating_out_of_range")
        if reasons:
            row.quality_status = "quarantined"
            quarantined.append({"id": row.id, "reasons": reasons})
        else:
            row.quality_status = "validated"
            accepted.append(row.id)
    db.commit()
    return {"accepted_ids": accepted, "quarantined": quarantined,
            "accepted_count": len(accepted), "quarantined_count": len(quarantined)}
