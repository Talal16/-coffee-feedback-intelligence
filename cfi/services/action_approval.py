"""An improvement action (Issue) becomes work only after the business owner approves it.

Only the owner decides. Admins and staff can propose and read, not approve. Decisions are final.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from cfi.db.models import Issue
from cfi.services.growth_intelligence import record_server_event


class ApprovalError(Exception):
    pass


def decide_issue(db: Session, issue: Issue, role: str, approver: str, approve: bool) -> Issue:
    if role != "owner":
        raise PermissionError("Only the owner can approve an action")
    if issue.approval_status != "proposed":
        raise ApprovalError("Action is already decided")
    issue.approval_status = "approved" if approve else "rejected"
    issue.approved_by = approver
    issue.approved_at = datetime.now(timezone.utc)
    if approve:
        record_server_event(db, "action_approved", tenant_id=issue.tenant_id)
    return issue
