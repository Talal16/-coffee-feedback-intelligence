"""Read-only tenant-scoped audit event history."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import AuditEvent
from cfi.db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events")
def list_audit_events(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    action: str | None = Query(default=None, max_length=100),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    query = db.query(AuditEvent).filter_by(tenant_id=principal.tenant_id)
    if action:
        query = query.filter(AuditEvent.action == action)
    rows = query.order_by(AuditEvent.created_at.desc()).offset(offset).limit(limit).all()
    return [{
        "id": row.id,
        "actor_type": row.actor_type,
        "action": row.action,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "metadata": row.event_metadata,
        "created_at": row.created_at,
    } for row in rows]
