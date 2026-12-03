from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.db.models import Feedback
from cfi.schemas.feedback import FeedbackCreate, FeedbackRead
from cfi.services.collection import collect_feedback_batch

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackRead, status_code=201)
def create_feedback(payload: FeedbackCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    run, accepted, failed = collect_feedback_batch(db, principal.tenant_id, payload.source,
        [payload.model_dump(exclude={"source"})], permissions_verified=True)
    row = db.query(Feedback).filter_by(tenant_id=principal.tenant_id).order_by(Feedback.created_at.desc()).first()
    if not accepted or row is None:
        raise HTTPException(status_code=422, detail={"message": "Feedback was not accepted", "failed": failed})
    return row


@router.get("", response_model=list[FeedbackRead])
def list_feedback(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                  principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return (db.query(Feedback).filter_by(tenant_id=principal.tenant_id)
            .order_by(Feedback.occurred_at.desc()).offset(offset).limit(limit).all())
