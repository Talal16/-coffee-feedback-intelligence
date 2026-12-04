"""Tenant-managed outbound webhook subscriptions and delivery history."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import WebhookDelivery, WebhookEndpoint
from cfi.db.session import get_db
from cfi.services.outbound_webhooks import (
    SUPPORTED_EVENTS, signing_secret, validate_destination,
)

router = APIRouter(prefix="/webhooks", tags=["outbound-webhooks"])


class WebhookEndpointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=10, max_length=2048)
    event_types: list[str] = Field(min_length=1, max_length=25)


def _endpoint_view(row: WebhookEndpoint) -> dict:
    return {
        "id": row.id, "url": row.url, "event_types": row.event_types,
        "active": row.active, "created_at": row.created_at, "updated_at": row.updated_at,
    }


@router.post("/endpoints", status_code=201)
def create_endpoint(
    payload: WebhookEndpointCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if (settings.app_env != "development" and len(settings.cfi_outbound_webhook_master_key) < 32):
        raise HTTPException(status_code=503, detail="Outbound webhook signing is not configured")
    if len(set(payload.event_types)) != len(payload.event_types):
        raise HTTPException(status_code=422, detail="event_types must not contain duplicates")
    invalid = set(payload.event_types) - SUPPORTED_EVENTS - {"*"}
    if invalid:
        raise HTTPException(status_code=422, detail=f"Unsupported event types: {', '.join(sorted(invalid))}")
    validate_destination(payload.url)
    count = db.query(WebhookEndpoint).filter_by(tenant_id=principal.tenant_id, active=True).count()
    if count >= 20:
        raise HTTPException(status_code=409, detail="Tenant endpoint limit (20) reached")
    row = WebhookEndpoint(
        id=str(uuid4()), tenant_id=principal.tenant_id,
        url=payload.url, event_types=payload.event_types, active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        **_endpoint_view(row),
        "signing_secret": signing_secret(row.id, row.tenant_id),
        "secret_notice": "Store this secret securely; it is shown only at endpoint creation.",
    }


@router.get("/endpoints")
def list_endpoints(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    rows = db.query(WebhookEndpoint).filter_by(
        tenant_id=principal.tenant_id
    ).order_by(WebhookEndpoint.created_at.desc()).all()
    return [_endpoint_view(row) for row in rows]


@router.delete("/endpoints/{endpoint_id}", status_code=204)
def disable_endpoint(
    endpoint_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    row = db.query(WebhookEndpoint).filter_by(
        id=endpoint_id, tenant_id=principal.tenant_id
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found")
    row.active = False
    db.commit()


@router.get("/endpoints/{endpoint_id}/deliveries")
def list_deliveries(
    endpoint_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    endpoint = db.query(WebhookEndpoint).filter_by(
        id=endpoint_id, tenant_id=principal.tenant_id
    ).first()
    if endpoint is None:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found")
    rows = db.query(WebhookDelivery).filter_by(
        endpoint_id=endpoint_id, tenant_id=principal.tenant_id
    ).order_by(WebhookDelivery.created_at.desc()).offset(offset).limit(limit).all()
    return [{
        "id": row.id, "event_id": row.event_id, "event_type": row.event_type,
        "status": row.status, "attempts": row.attempts, "max_attempts": row.max_attempts,
        "last_status_code": row.last_status_code, "last_error": row.last_error,
        "available_at": row.available_at, "created_at": row.created_at,
    } for row in rows]


@router.post("/deliveries/{delivery_id}/retry", status_code=202)
def retry_delivery(
    delivery_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    row = db.query(WebhookDelivery).filter_by(
        id=delivery_id, tenant_id=principal.tenant_id
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Webhook delivery not found")
    if row.status not in {"failed", "retrying"}:
        raise HTTPException(status_code=409, detail="Only failed or retrying deliveries can be requeued")
    row.status = "pending"
    row.attempts = 0
    row.available_at = datetime.now(timezone.utc)
    row.locked_at = None
    row.locked_by = None
    row.last_error = None
    row.last_status_code = None
    db.commit()
    return {"id": row.id, "status": row.status}
