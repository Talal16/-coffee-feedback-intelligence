"""Append-only audit event writer for tenant business actions."""
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import AuditEvent
from cfi.services.outbound_webhooks import enqueue_event


def record_audit_event(
    db: Session,
    tenant_id: str,
    action: str,
    entity_type: str,
    entity_id: str,
    metadata: dict | None = None,
) -> None:
    enqueue_event(db, tenant_id, action, {
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "metadata": metadata or {},
    })
    db.add(AuditEvent(
        id=str(uuid4()),
        tenant_id=tenant_id,
        actor_type="tenant_api_key",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        event_metadata=metadata or {},
    ))
