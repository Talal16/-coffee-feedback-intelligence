"""Approved actions become tasks per branch and role. Staff mark them done; an admin verifies.

Splitting needs an approved action. Nothing here sends a message or changes anything outside CFI.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import ActionTask, BusinessBranch, Issue

ASSIGNABLE_ROLES = ("branch_manager", "staff")
MAX_TASKS_PER_SPLIT = 50
DONE_ROLES = ("staff", "analyst", "admin", "owner")
VERIFY_ROLES = ("admin", "owner")


class ActionTaskError(Exception):
    pass


def split_action(db: Session, issue: Issue, branch_ids: list[str], roles: list[str], actor: str) -> list[ActionTask]:
    if issue.approval_status != "approved":
        raise ActionTaskError("Only an approved action can be split into tasks")
    if not branch_ids or not roles:
        raise ActionTaskError("Choose at least one branch and one role")
    if any(role not in ASSIGNABLE_ROLES for role in roles):
        raise ActionTaskError("Unknown role")
    if len(branch_ids) * len(roles) > MAX_TASKS_PER_SPLIT:
        raise ActionTaskError(f"A split creates at most {MAX_TASKS_PER_SPLIT} tasks")
    branches = {
        b.id for b in db.query(BusinessBranch).filter_by(tenant_id=issue.tenant_id, active=True)
        .filter(BusinessBranch.id.in_(branch_ids)).all()
    }
    if branches != set(branch_ids):
        raise ActionTaskError("Every branch must belong to this business and be active")
    rows = []
    for branch_id in dict.fromkeys(branch_ids):
        for role in dict.fromkeys(roles):
            row = ActionTask(id=str(uuid4()), tenant_id=issue.tenant_id, issue_id=issue.id,
                             branch_id=branch_id, assigned_role=role, title=issue.title, status="todo",
                             note="", created_at=datetime.now(timezone.utc))
            db.add(row)
            rows.append(row)
    return rows


def mark_done(db: Session, task: ActionTask, role: str, actor: str, note: str) -> ActionTask:
    if role not in DONE_ROLES:
        raise PermissionError("Your role cannot mark tasks done")
    if task.status != "todo":
        raise ActionTaskError("Task is not open")
    task.status = "done"
    task.note = note
    task.done_by = actor
    task.done_at = datetime.now(timezone.utc)
    return task


def verify(db: Session, task: ActionTask, role: str, actor: str) -> ActionTask:
    if role not in VERIFY_ROLES:
        raise PermissionError("Only an admin or owner can verify a task")
    if task.status != "done":
        raise ActionTaskError("Only a done task can be verified")
    task.status = "verified"
    task.verified_by = actor
    task.verified_at = datetime.now(timezone.utc)
    return task
