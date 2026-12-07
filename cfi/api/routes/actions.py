"""Closed loop for improvement actions: verify the outcome, and gate any external communication."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import Issue, OutreachRequest
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.outcome_verification import verify_outcome
from cfi.services.outreach import NotAllowed, create_request, decide

router = APIRouter(tags=["actions"])


class OutreachCreate(BaseModel):
    channel: str = Field(min_length=2, max_length=40)
    message: str = Field(min_length=1, max_length=4000)


class OutreachDecision(BaseModel):
    approve: bool


@router.get("/issues/{issue_id}/verification")
def issue_verification(issue_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                       db: Session = Depends(get_db)):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    return verify_outcome(issue)


@router.post("/issues/{issue_id}/outreach", status_code=201)
def request_outreach(issue_id: str, payload: OutreachCreate,
                     principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    row = create_request(db, principal.tenant_id, issue.id, payload.channel, payload.message,
                         requested_by=principal.api_key_id or principal.role)
    record_audit_event(db, principal.tenant_id, "outreach.requested", "issue", issue.id,
                       {"channel": payload.channel})
    db.commit()
    return {"id": row.id, "status": row.status, "sent": False}


@router.post("/outreach/{request_id}/decision")
def decide_outreach(request_id: str, payload: OutreachDecision,
                    principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    row = db.query(OutreachRequest).filter_by(id=request_id, tenant_id=principal.tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")
    try:
        decide(db, row, principal.role, principal.api_key_id or principal.role, payload.approve)
    except NotAllowed as exc:
        raise HTTPException(status_code=403 if "owner or admin" in str(exc) else 409, detail=str(exc))
    record_audit_event(db, principal.tenant_id, "outreach.decided", "outreach", row.id,
                       {"status": row.status})
    db.commit()
    return {"id": row.id, "status": row.status, "sent": False}
