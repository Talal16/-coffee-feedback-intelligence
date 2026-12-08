"""External communication is never sent from CFI without an explicit approval by an owner or admin.

This module only records requests and decisions. There is no send path in this change.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import OutreachRequest

APPROVER_ROLES = ("owner", "admin")


class NotAllowed(Exception):
    pass


def create_request(db: Session, tenant_id: str, issue_id: str, channel: str, message: str,
                   requested_by: str) -> OutreachRequest:
    row = OutreachRequest(id=str(uuid4()), tenant_id=tenant_id, issue_id=issue_id, channel=channel,
                          message=message, status="pending", requested_by=requested_by)
    db.add(row)
    return row


def decide(db: Session, row: OutreachRequest, role: str, approver: str, approve: bool) -> OutreachRequest:
    if role not in APPROVER_ROLES:
        raise NotAllowed("Only an owner or admin can approve external communication")
    if row.status != "pending":
        raise NotAllowed("Request is already decided")
    row.status = "approved" if approve else "rejected"
    row.decided_by = approver
    row.decided_at = datetime.now(timezone.utc)
    return row
