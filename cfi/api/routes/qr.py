from io import BytesIO
from uuid import uuid4
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import QRTarget, BusinessBranch, BusinessProduct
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


@router.post("/qr/targets", status_code=201)
def create_qr_target(payload: QRCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    from cfi.services.collection import ensure_tenant
    ensure_tenant(db, principal.tenant_id)
    if payload.branch_id and db.query(BusinessBranch.id).filter_by(
        id=payload.branch_id, tenant_id=principal.tenant_id, active=True
    ).first() is None:
        raise HTTPException(status_code=422, detail="Branch does not exist in this tenant")
    if payload.product_id and db.query(BusinessProduct.id).filter_by(
        id=payload.product_id, tenant_id=principal.tenant_id, active=True
    ).first() is None:
        raise HTTPException(status_code=422, detail="Product does not exist in this tenant")
    token = uuid4().hex + uuid4().hex
    target = QRTarget(id=str(uuid4()), token=token, tenant_id=principal.tenant_id,
                      label=payload.label, branch_id=payload.branch_id, product_id=payload.product_id)
    db.add(target); db.commit(); db.refresh(target)
    return {"id": target.id, "label": target.label, "token": token,
            "feedback_url": f"{get_settings().cfi_customer_portal_base_url.rstrip("/")}/q/{token}",
            "qr_image_url": f"/api/v1/qr/targets/{target.id}/image"}


@router.get("/qr/targets/{target_id}/image")
def qr_image(target_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
             db: Session = Depends(get_db)):
    target = db.query(QRTarget).filter_by(id=target_id, tenant_id=principal.tenant_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="QR target not found")
    portal_url = get_settings().cfi_customer_portal_base_url.rstrip("/") + f"/q/{target.token}"
    image = qrcode.make(portal_url)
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
    record = {"rating": payload.rating, "text": payload.text, "branch_id": target.branch_id,
              "product_id": target.product_id, "qr_target_id": target.id}
    run, accepted, failed = collect_feedback_batch(
        db, target.tenant_id, "qr", [record], permissions_verified=True
    )
    if accepted != 1:
        raise HTTPException(status_code=422, detail="Feedback could not be accepted")
    return {"status": "received", "message": "Thank you for your feedback"}
