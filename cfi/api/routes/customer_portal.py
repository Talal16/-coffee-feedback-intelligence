"""Customer portal (public, by QR token) and the owner's view of customer cases (admin/owner, tenant-scoped).

Public calls carry device secrets in the request body, never in the URL, and are rate-limited per IP and QR.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import Feedback, FeedbackAttachment, FeedbackCase, Issue, PortalCustomer, QRTarget
from cfi.db.session import get_db
from cfi.services import customer_portal as portal
from cfi.services import customer_thread as thread
from cfi.services.audit import record_audit_event
from cfi.services.rate_limit import consume_public_rate_limit

public_router = APIRouter(prefix="/public/qr/{token}", tags=["customer-portal"])
owner_router = APIRouter(prefix="/customer-care", tags=["customer-care"])


def _target(db: Session, token: str) -> QRTarget:
    target = db.query(QRTarget).filter_by(token=token, active=True).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Feedback QR is unavailable")
    return target


def _limit(db: Session, target: QRTarget, request: Request, scope: str, limit: int) -> None:
    client_ip = request.client.host if request.client else "unknown"
    try:
        count = consume_public_rate_limit(db, tenant_id=target.tenant_id, scope=f"{scope}:{target.token}",
                                          client_ip=client_ip, limit=limit, window_seconds=60)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Public feedback protection is not configured") from exc
    if count > limit:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute.",
                            headers={"Retry-After": "60"})


def _raise(exc: portal.PortalError):
    raise HTTPException(status_code=exc.http_status, detail=exc.code)


class Registration(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=254)
    consent_store: bool = False
    consent_contact: bool = False


class DeviceAuth(BaseModel):
    customer_token: str | None = Field(default=None, max_length=200)
    receipts: list[str] = Field(default_factory=list, max_length=100)


class CustomerMessage(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    receipt: str | None = Field(default=None, max_length=200)
    customer_token: str | None = Field(default=None, max_length=200)


def customer_case_view(db: Session, case: FeedbackCase) -> dict:
    view = portal.case_view(db, case)
    view["messages"] = [thread.message_view(m) for m in thread.messages(db, case)]
    return view


@public_router.post("/register", status_code=201)
def register(token: str, payload: Registration, request: Request, db: Session = Depends(get_db)):
    target = _target(db, token)
    _limit(db, target, request, "portal-register", 5)
    try:
        customer, secret = portal.register(db, target.tenant_id, name=payload.name, phone=payload.phone,
                                           email=payload.email, consent_store=payload.consent_store,
                                           consent_contact=payload.consent_contact)
    except portal.PortalError as exc:
        db.rollback()
        _raise(exc)
    db.commit()
    return {"customer_token": secret, "name": customer.display_name,
            "consent_contact": customer.consent_contact}


@public_router.post("/history")
def history(token: str, payload: DeviceAuth, request: Request, db: Session = Depends(get_db)):
    target = _target(db, token)
    _limit(db, target, request, "portal-read", 60)
    customer = portal.customer_for_token(db, target.tenant_id, payload.customer_token)
    cases = portal.cases_for(db, target.tenant_id, customer, payload.receipts)
    db.commit()
    return {"customer": {"name": customer.display_name, "consent_contact": customer.consent_contact}
            if customer else None,
            "items": [customer_case_view(db, c) for c in cases]}


@public_router.post("/cases/{case_id}/photo", status_code=201)
async def add_photo(token: str, case_id: str, request: Request, file: UploadFile = File(...),
                    receipt: str | None = Form(default=None), customer_token: str | None = Form(default=None),
                    db: Session = Depends(get_db)):
    target = _target(db, token)
    _limit(db, target, request, "portal-photo", 6)
    raw = await file.read(portal.MAX_PHOTO_BYTES + 1)
    customer = portal.customer_for_token(db, target.tenant_id, customer_token)
    try:
        case = portal.case_for_customer(db, target.tenant_id, case_id, customer, receipt)
        row = portal.add_photo(db, case, raw)
    except portal.PortalError as exc:
        db.rollback()
        _raise(exc)
    db.commit()
    return {"id": row.id, "size_bytes": row.size_bytes}


@public_router.post("/cases/{case_id}/messages", status_code=201)
def customer_reply(token: str, case_id: str, payload: CustomerMessage, request: Request,
                   db: Session = Depends(get_db)):
    target = _target(db, token)
    _limit(db, target, request, "portal-message", 10)
    customer = portal.customer_for_token(db, target.tenant_id, payload.customer_token)
    try:
        case = portal.case_for_customer(db, target.tenant_id, case_id, customer, payload.receipt)
        message = thread.customer_message(db, case, payload.body)
    except (portal.PortalError, thread.ThreadError) as exc:
        db.rollback()
        raise HTTPException(status_code=exc.http_status, detail=exc.code)
    db.commit()
    return thread.message_view(message)


@public_router.post("/forget")
def forget(token: str, payload: DeviceAuth, request: Request, db: Session = Depends(get_db)):
    target = _target(db, token)
    _limit(db, target, request, "portal-register", 5)
    customer = portal.customer_for_token(db, target.tenant_id, payload.customer_token)
    if customer is None:
        raise HTTPException(status_code=404, detail="not_found")
    portal.forget(db, customer)
    db.commit()
    return {"forgotten": True}


# Owner / manager side --------------------------------------------------------------------------

class CaseUpdate(BaseModel):
    status: str = Field(pattern="^(received|in_progress|resolved)$")


def _owner_case(db: Session, tenant_id: str, case_id: str) -> FeedbackCase:
    case = db.query(FeedbackCase).filter_by(id=case_id, tenant_id=tenant_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def owner_case_view(db: Session, case: FeedbackCase) -> dict:
    view = portal.case_view(db, case)
    fb = db.query(Feedback).filter_by(id=case.feedback_id, tenant_id=case.tenant_id).first()
    customer = (db.query(PortalCustomer).filter_by(id=case.portal_customer_id, tenant_id=case.tenant_id).first()
                if case.portal_customer_id else None)
    view.update({
        "feedback_id": case.feedback_id,
        "issue_id": case.issue_id,
        "messages": [thread.message_view(m, include_delivery=True) for m in thread.messages(db, case)],
        "branch_id": fb.branch_id if fb else None,
        "photo_ids": [r.id for r in db.query(FeedbackAttachment.id)
                      .filter_by(tenant_id=case.tenant_id, case_id=case.id).all()],
        "customer": {"name": customer.display_name, "has_phone": bool(customer.phone_e164),
                     "has_email": bool(customer.email), "consent_contact": customer.consent_contact,
                     "whatsapp_contact_id": customer.whatsapp_contact_id} if customer else None,
    })
    return view


@owner_router.get("/cases")
def list_cases(status: str | None = None, principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    query = db.query(FeedbackCase).filter_by(tenant_id=principal.tenant_id)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(FeedbackCase.created_at.desc()).limit(200).all()
    return {"items": [owner_case_view(db, c) for c in rows]}


@owner_router.patch("/cases/{case_id}")
def update_case(case_id: str, payload: CaseUpdate, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    case = _owner_case(db, principal.tenant_id, case_id)
    portal.set_status(db, case, payload.status, principal.api_key_id or principal.role)
    db.commit()
    return owner_case_view(db, case)


@owner_router.get("/cases/{case_id}/photos/{photo_id}")
def case_photo(case_id: str, photo_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    row = db.query(FeedbackAttachment).filter_by(id=photo_id, case_id=case_id,
                                                 tenant_id=principal.tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return Response(content=row.data, media_type=row.content_type,
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


class StaffReply(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    send_whatsapp: bool = True


@owner_router.post("/cases/{case_id}/messages", status_code=201)
def staff_reply(case_id: str, payload: StaffReply, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    """Owner or manager reply. Shows in the customer's app; WhatsApp only via opt-in, window and approval."""
    case = _owner_case(db, principal.tenant_id, case_id)
    try:
        message = thread.staff_reply(db, case, payload.body, principal.role,
                                     principal.api_key_id or principal.role, payload.send_whatsapp)
    except thread.ThreadError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.http_status, detail=exc.code)
    db.commit()
    return thread.message_view(message, include_delivery=True)


class ImprovementFromCase(BaseModel):
    title: str = Field(min_length=3, max_length=240)


@owner_router.post("/cases/{case_id}/improvement", status_code=201)
def improvement_from_case(case_id: str, payload: ImprovementFromCase,
                          principal: TenantPrincipal = Depends(get_tenant_principal),
                          db: Session = Depends(get_db)):
    """Propose an improvement action with this complaint as evidence. It still needs the owner's approval."""
    from uuid import uuid4

    case = _owner_case(db, principal.tenant_id, case_id)
    if case.issue_id:
        raise HTTPException(status_code=409, detail="Case already linked to an improvement")
    issue = Issue(id=str(uuid4()), tenant_id=principal.tenant_id, title=payload.title,
                  evidence_ids=[case.feedback_id])
    db.add(issue)
    db.flush()
    thread.link_issue(db, case, issue)
    record_audit_event(db, principal.tenant_id, "issue.created", "issue", issue.id,
                       {"priority": issue.priority, "from_case": case.id})
    db.commit()
    return {"issue_id": issue.id, "approval_status": issue.approval_status, "case": owner_case_view(db, case)}
