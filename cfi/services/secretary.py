"""Rafiq as secretary: an approved WhatsApp team request runs one whitelisted action, once.

The team member's text is matched against a fixed grammar when the request is saved; it is never given to a
model or run as a command. Only two actions exist:

    request task <branch_id> <title>     / طلب مهمة <branch_id> <العنوان>   -> create_task
    request remind <branch_id|all>       / طلب تذكير <branch_id|الكل>        -> send_reminder

Anything else is stored with action "none": the owner can still approve it as a note, and nothing runs.
Nothing runs before the owner approves. send_reminder never sends by itself: it queues WhatsApp messages
that wait for approval in the WhatsApp tab, under the channel's opt-in and 24-hour rules.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import ActionTask, BusinessBranch, Issue, WhatsAppContact, WhatsAppTeamRequest
from cfi.services import rafiq
from cfi.services.audit import record_audit_event
from cfi.services.whatsapp_owner import WhatsAppError, request_message

WHITELIST = ("create_task", "send_reminder")
TASK_WORDS = ("task", "مهمة", "مهمه")
REMIND_WORDS = ("remind", "reminder", "تذكير", "فكر", "فكّر")
ALL_WORDS = ("all", "الكل", "كله")
REMIND_ROLES = ("analyst", "admin")
MAX_TITLE = 200


def parse(body: str) -> tuple[str, dict | None]:
    """Map a request body to (action, args). Unknown shapes map to ("none", None)."""
    parts = (body or "").strip().split(None, 2)
    if not parts:
        return "none", None
    verb = parts[0].lower()
    if verb in TASK_WORDS and len(parts) == 3:
        title = parts[2].strip()[:MAX_TITLE]
        if len(parts[1]) <= 100 and len(title) >= 3:
            return "create_task", {"branch_id": parts[1], "title": title}
    if verb in REMIND_WORDS and len(parts) == 2:
        target = parts[1].lower()
        return "send_reminder", {"branch_id": None if target in ALL_WORDS else parts[1][:100]}
    return "none", None


def describe(row: WhatsAppTeamRequest) -> str:
    args = row.action_args or {}
    if row.action == "create_task":
        return f"Create a staff task in {args.get('branch_id')}: {args.get('title')}"
    if row.action == "send_reminder":
        return f"Remind the team about open tasks in {args.get('branch_id') or 'all branches'}"
    return "No action (note only)"


def _branch_ok(db: Session, tenant_id: str, branch_id: str) -> bool:
    return db.query(BusinessBranch.id).filter_by(tenant_id=tenant_id, id=branch_id, active=True).first() is not None


def _create_task(db: Session, row: WhatsAppTeamRequest, actor: str, now: datetime) -> str:
    args = row.action_args or {}
    branch_id, title = args.get("branch_id"), args.get("title")
    if not isinstance(branch_id, str) or not isinstance(title, str) or not _branch_ok(db, row.tenant_id, branch_id):
        return "failed:unknown_branch"
    # The owner's approval of the request is the approval of this small action.
    issue = Issue(id=str(uuid4()), tenant_id=row.tenant_id, title=title, priority="medium",
                  description=f"From a WhatsApp team request ({row.id}), approved by the owner.",
                  evidence_ids=[], approval_status="approved", approved_by=actor, approved_at=now)
    task = ActionTask(id=str(uuid4()), tenant_id=row.tenant_id, issue_id=issue.id, branch_id=branch_id,
                      assigned_role="staff", title=title, status="todo", note="", created_at=now)
    db.add_all([issue, task])
    db.flush()
    record_audit_event(db, row.tenant_id, "secretary.task_created", "action_task", task.id,
                       {"request_id": row.id, "issue_id": issue.id, "branch_id": branch_id})
    return f"task_created:{task.id}"


def _send_reminder(db: Session, row: WhatsAppTeamRequest, actor: str) -> str:
    branch_id = (row.action_args or {}).get("branch_id")
    if branch_id is not None and not _branch_ok(db, row.tenant_id, branch_id):
        return "failed:unknown_branch"
    query = db.query(ActionTask).filter_by(tenant_id=row.tenant_id, status="todo")
    if branch_id:
        query = query.filter_by(branch_id=branch_id)
    open_tasks = query.count()
    if open_tasks == 0:
        return "no_open_tasks"
    text = (f"{rafiq.NAME_AR}: عندكم {open_tasks} مهمة مفتوحة"
            f"{' في ' + branch_id if branch_id else ''}. افتحوا تطبيق المهام وقفلوها.\n"
            f"{rafiq.NAME_EN}: {open_tasks} open task(s){' in ' + branch_id if branch_id else ''}. "
            "Open the staff app to close them.")
    contacts = db.query(WhatsAppContact).filter(
        WhatsAppContact.tenant_id == row.tenant_id, WhatsAppContact.kind == "team",
        WhatsAppContact.team_active.is_(True), WhatsAppContact.verified_at.isnot(None),
        WhatsAppContact.team_role.in_(REMIND_ROLES)).limit(50).all()
    queued = 0
    for contact in contacts:
        try:
            with db.begin_nested():
                request_message(db, row.tenant_id, contact, text=text, template_name=None, template_language="",
                                idempotency_key=f"reminder:{row.id}:{contact.id}", actor=actor)
            queued += 1
        except WhatsAppError:
            continue  # not opted in or outside the 24-hour window: skipped, never forced
    record_audit_event(db, row.tenant_id, "secretary.reminders_queued", "whatsapp_team_request", row.id,
                       {"queued": queued, "open_tasks": open_tasks})
    return f"reminders_waiting_approval:{queued}"


def execute(db: Session, row: WhatsAppTeamRequest, actor: str, now: datetime | None = None) -> str:
    """Run the request's action once, only after owner approval and only from the whitelist."""
    db.refresh(row)  # the decision is a conditional UPDATE; read the stored status, not a stale copy
    if row.status != "approved":
        raise PermissionError("request_not_approved")
    if row.executed_at is not None:
        return row.result or ""
    now = now or datetime.now(timezone.utc)
    if row.action not in WHITELIST:
        result = "no_action"
    elif row.action == "create_task":
        result = _create_task(db, row, actor, now)
    else:
        result = _send_reminder(db, row, actor)
    row.executed_at = now
    row.result = result[:200]
    record_audit_event(db, row.tenant_id, "secretary.request_executed", "whatsapp_team_request", row.id,
                       {"action": row.action, "result": row.result})
    return row.result
