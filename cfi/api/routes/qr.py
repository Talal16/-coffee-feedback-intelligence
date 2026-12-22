from io import BytesIO
from uuid import uuid4
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy.orm import Session
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.api.routes.branding import logo_response
from cfi.db.models import Feedback, QRTarget, BusinessBranch, BusinessProduct, Tenant
from cfi.services import branding, customer_portal
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch
from cfi.services.rate_limit import consume_public_rate_limit

router = APIRouter(tags=["qr-feedback"])


class QRCreate(BaseModel):
    label: str = Field(min_length=2, max_length=160)
    branch_id: str | None = Field(default=None, max_length=100)
    product_id: str | None = Field(default=None, max_length=100)


class PublicQRFeedback(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=4000)
    # Optional: set only when the customer registered on this device. Anonymous feedback needs nothing.
    customer_token: str | None = Field(default=None, max_length=200)


class QRAvailability(BaseModel):
    active: StrictBool


def _check_catalog(db: Session, tenant_id: str, branch_id: str | None, product_id: str | None):
    if branch_id and db.query(BusinessBranch.id).filter_by(
        id=branch_id, tenant_id=tenant_id, active=True
    ).first() is None:
        raise HTTPException(status_code=422, detail="Branch does not exist in this tenant")
    if product_id and db.query(BusinessProduct.id).filter_by(
        id=product_id, tenant_id=tenant_id, active=True
    ).first() is None:
        raise HTTPException(status_code=422, detail="Product does not exist in this tenant")


@router.put("/qr/targets/{target_id}/availability")
def set_availability(target_id: str, payload: QRAvailability,
                     principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    if principal.role not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Admin role required")
    target = db.query(QRTarget).filter_by(id=target_id, tenant_id=principal.tenant_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="QR target not found")
    if payload.active:
        _check_catalog(db, principal.tenant_id, target.branch_id, target.product_id)
    target.active = payload.active
    db.commit()
    return {"id": target.id, "active": target.active}


@router.post("/qr/targets", status_code=201)
def create_qr_target(payload: QRCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    from cfi.services.collection import ensure_tenant
    ensure_tenant(db, principal.tenant_id)
    _check_catalog(db, principal.tenant_id, payload.branch_id, payload.product_id)
    token = uuid4().hex + uuid4().hex
    target = QRTarget(id=str(uuid4()), token=token, tenant_id=principal.tenant_id,
                      label=payload.label, branch_id=payload.branch_id, product_id=payload.product_id)
    db.add(target); db.commit(); db.refresh(target)
    return {"id": target.id, "label": target.label, "token": token,
            "feedback_url": f"{get_settings().cfi_customer_portal_base_url.rstrip("/")}/q/{token}",
            "qr_image_url": f"/api/v1/qr/targets/{target.id}/image"}


def _portal_url(target: QRTarget) -> str:
    return get_settings().cfi_customer_portal_base_url.rstrip("/") + f"/q/{target.token}"


@router.get("/qr/targets")
def list_qr_targets(include_paused: bool = False, principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    if include_paused and principal.role not in {"admin", "owner"}:
        raise HTTPException(status_code=403, detail="Admin role required")
    targets = db.query(QRTarget).filter_by(tenant_id=principal.tenant_id)
    if not include_paused:
        targets = targets.filter_by(active=True)
    rows = targets.order_by(QRTarget.created_at.asc()).all()
    return {"items": [{"id": t.id, "label": t.label, "branch_id": t.branch_id, "product_id": t.product_id,
                       "feedback_url": _portal_url(t), "active": t.active} for t in rows]}


@router.get("/qr/targets/{target_id}/poster")
def qr_poster(target_id: str, format: str = "pdf", size: str = "a4",
              principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """Printable poster (PDF, A4/A5) or a PNG for sharing online. Business logo, QR, Rafiq attribution."""
    target = db.query(QRTarget).filter_by(id=target_id, tenant_id=principal.tenant_id, active=True).first()
    if target is None:
        raise HTTPException(status_code=404, detail="QR target not found")
    if format not in ("pdf", "png") or size not in branding.SIZES:
        raise HTTPException(status_code=422, detail="Use format pdf|png and size a4|a5|share")
    raster = branding.get_logo(db, principal.tenant_id, branding.LOGO_RASTER)
    data, media_type = branding.poster_bytes(_portal_url(target), raster.data if raster else None, size, format)
    filename = f"rafiq-qr-poster-{size}.{format}"
    return Response(content=data, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/public/qr/{token}/branding")
def public_branding(token: str, db: Session = Depends(get_db)):
    """What the customer portal shows at the top: the business name and whether a logo exists."""
    target = db.query(QRTarget).filter_by(token=token, active=True).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Feedback QR is unavailable")
    tenant = db.get(Tenant, target.tenant_id)
    return {"business_name": tenant.name if tenant else "",
            "has_logo": branding.get_logo(db, target.tenant_id) is not None,
            "business_key": customer_portal.business_key(target.tenant_id)}


@router.get("/public/qr/{token}/logo")
def public_logo(token: str, db: Session = Depends(get_db)):
    target = db.query(QRTarget).filter_by(token=token, active=True).first()
    row = branding.get_logo(db, target.tenant_id) if target else None
    if row is None:
        raise HTTPException(status_code=404, detail="No logo")
    return logo_response(row)


@router.get("/qr/targets/{target_id}/image")
def qr_image(target_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
             db: Session = Depends(get_db)):
    target = db.query(QRTarget).filter_by(id=target_id, tenant_id=principal.tenant_id, active=True).first()
    if target is None:
        raise HTTPException(status_code=404, detail="QR target not found")
    image = qrcode.make(_portal_url(target))
    output = BytesIO(); image.save(output, format="PNG"); output.seek(0)
    return StreamingResponse(output, media_type="image/png")


@router.post("/public/qr/{token}/feedback", status_code=201)
def submit_qr_feedback(
    token: str,
    payload: PublicQRFeedback,
    request: Request,
    db: Session = Depends(get_db),
):
    target = db.query(QRTarget).filter_by(token=token, active=True).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Feedback QR is unavailable")
    client_ip = request.client.host if request.client else "unknown"
    try:
        request_count = consume_public_rate_limit(
            db, tenant_id=target.tenant_id, scope=f"qr:{target.token}",
            client_ip=client_ip, limit=5, window_seconds=60
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Public feedback protection is not configured") from exc
    if request_count > 5:
        raise HTTPException(
            status_code=429,
            detail="Too many submissions. Please wait before trying again.",
            headers={"Retry-After": "60"},
        )
    customer = customer_portal.customer_for_token(db, target.tenant_id, payload.customer_token)
    external_id = f"portal:{uuid4()}"
    record = {"rating": payload.rating, "text": payload.text, "branch_id": target.branch_id,
              "product_id": target.product_id, "qr_target_id": target.id, "external_id": external_id}
    if customer is not None:
        record["customer_ref"] = customer_portal.CUSTOMER_REF_PREFIX + customer.id
    run, accepted, failed = collect_feedback_batch(
        db, target.tenant_id, "qr", [record], permissions_verified=True
    )
    if accepted != 1:
        raise HTTPException(status_code=422, detail="Feedback could not be accepted")
    feedback = db.query(Feedback.id).filter_by(tenant_id=target.tenant_id, source="qr",
                                               external_id=external_id).first()
    case, receipt = customer_portal.open_case(db, target, feedback.id, customer)
    db.commit()
    # The receipt is shown once; the device keeps it to follow this feedback without registering.
    return {"status": "received", "message": "Thank you for your feedback",
            "case_id": case.id, "receipt": receipt}
