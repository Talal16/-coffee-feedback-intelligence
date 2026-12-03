from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.schemas.feedback import FeedbackCreate
from cfi.services.collection import collect_feedback_batch

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", status_code=201)
def create_feedback(
    payload: FeedbackCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    # JSON mode converts datetime values before they are persisted inside JSON raw_payload.
    record = payload.model_dump(mode="json", exclude={"source"})
    run, accepted, failed = collect_feedback_batch(
        db, principal.tenant_id, payload.source, [record], permissions_verified=True
    )
    if accepted != 1:
        raise HTTPException(
            status_code=422,
            detail={"message": "Feedback was not accepted", "failed": failed},
        )
    return {"status": "accepted", "collection_run_id": run.id, "records_collected": accepted}


@router.get("")
def list_feedback(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    from cfi.db.models import Feedback

    return (
        db.query(Feedback)
        .filter_by(tenant_id=principal.tenant_id)
        .order_by(Feedback.occurred_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
