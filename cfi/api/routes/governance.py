"""Tenant privacy and AI governance settings."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import Tenant
from cfi.db.session import get_db
from cfi.services.ai_governance import current_period_key, get_or_create_settings
from cfi.services.collection import ensure_tenant
from cfi.services.audit import record_audit_event

router = APIRouter(prefix="/governance", tags=["governance"])


class AISettingsUpdate(BaseModel):
    enabled: bool
    monthly_request_limit: int = Field(default=100, ge=0, le=10000)


@router.get("/ai")
def get_ai_governance(principal: TenantPrincipal = Depends(get_tenant_principal),
                      db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    row = get_or_create_settings(db, principal.tenant_id)
    period = current_period_key()
    used = row.monthly_requests_used if row.period_key == period else 0
    return {
        "enabled": row.enabled,
        "deployment_enabled": get_settings().cfi_external_ai_enabled,
        "monthly_request_limit": row.monthly_request_limit,
        "monthly_requests_used": used,
        "monthly_requests_remaining": max(0, row.monthly_request_limit - used),
        "period_key": period,
        "reset_at": "next UTC calendar month",
    }


@router.put("/ai")
def update_ai_governance(payload: AISettingsUpdate,
                         principal: TenantPrincipal = Depends(get_tenant_principal),
                         db: Session = Depends(get_db)):
    if db.get(Tenant, principal.tenant_id) is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    row = get_or_create_settings(db, principal.tenant_id)
    row.enabled = payload.enabled
    row.monthly_request_limit = payload.monthly_request_limit
    row.updated_at = datetime.now(timezone.utc)
    record_audit_event(db, principal.tenant_id, "ai_governance.updated", "tenant_ai_settings", principal.tenant_id,
                       {"enabled": row.enabled, "monthly_request_limit": row.monthly_request_limit})
    db.commit()
    db.refresh(row)
    return {
        "enabled": row.enabled,
        "deployment_enabled": get_settings().cfi_external_ai_enabled,
        "monthly_request_limit": row.monthly_request_limit,
        "monthly_requests_used": row.monthly_requests_used if row.period_key == current_period_key() else 0,
        "period_key": current_period_key(),
    }
