"""Tenant-level consent and request-budget enforcement for external AI calls."""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from cfi.db.models import TenantAISettings


def current_period_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def get_or_create_settings(db: Session, tenant_id: str) -> TenantAISettings:
    row = db.get(TenantAISettings, tenant_id)
    if row is None:
        row = TenantAISettings(
            tenant_id=tenant_id,
            enabled=False,
            monthly_request_limit=100,
            monthly_requests_used=0,
            period_key=current_period_key(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def consume_ai_request(db: Session, tenant_id: str) -> dict:
    """Reserve one request before the provider call; failed attempts still count."""
    get_or_create_settings(db, tenant_id)
    row = (
        db.query(TenantAISettings)
        .filter_by(tenant_id=tenant_id)
        .with_for_update()
        .one()
    )
    if not row.enabled:
        raise HTTPException(status_code=403, detail="External AI processing is not enabled for this tenant")
    period = current_period_key()
    if row.period_key != period:
        row.period_key = period
        row.monthly_requests_used = 0
    if row.monthly_requests_used >= row.monthly_request_limit:
        raise HTTPException(status_code=429, detail="This tenant has reached its monthly external AI request limit")
    row.monthly_requests_used += 1
    used, limit = row.monthly_requests_used, row.monthly_request_limit
    db.commit()
    return {"monthly_requests_used": used, "monthly_request_limit": limit, "period_key": period}
