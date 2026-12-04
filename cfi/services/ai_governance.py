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
        row = TenantAISettings(tenant_id=tenant_id, enabled=False, monthly_request_limit=100,
                               monthly_requests_used=0, period_key=current_period_key())
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def consume_ai_request(db: Session, tenant_id: str) -> dict:
    """Atomically reserve one request; failed provider attempts still count."""
    row = get_or_create_settings(db, tenant_id)
    if not row.enabled:
        raise HTTPException(status_code=403, detail="External AI processing is not enabled for this tenant")
    period = current_period_key()
    if row.period_key != period:
        db.query(TenantAISettings).filter_by(tenant_id=tenant_id).update(
            {"period_key": period, "monthly_requests_used": 0}, synchronize_session=False
        )
        db.commit()

    # The conditional SQL UPDATE makes the budget check and increment one atomic
    # operation on both PostgreSQL and SQLite; concurrent calls cannot overspend.
    reserved = (
        db.query(TenantAISettings)
        .filter(
            TenantAISettings.tenant_id == tenant_id,
            TenantAISettings.enabled.is_(True),
            TenantAISettings.period_key == period,
            TenantAISettings.monthly_requests_used < TenantAISettings.monthly_request_limit,
        )
        .update(
            {TenantAISettings.monthly_requests_used: TenantAISettings.monthly_requests_used + 1},
            synchronize_session=False,
        )
    )
    db.commit()
    if not reserved:
        db.refresh(row)
        if not row.enabled:
            raise HTTPException(status_code=403, detail="External AI processing is not enabled for this tenant")
        raise HTTPException(status_code=429, detail="This tenant has reached its monthly external AI request limit")
    db.refresh(row)
    return {"monthly_requests_used": row.monthly_requests_used,
            "monthly_request_limit": row.monthly_request_limit, "period_key": period}
