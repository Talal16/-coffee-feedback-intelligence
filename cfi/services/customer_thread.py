"""Customer <-> owner thread per feedback, and closing the loop when the linked improvement is done.

Feedback -> Intelligence -> Action -> Improvement -> back to the customer:
- The owner or a manager (admin) replies on a case. The reply shows in the customer's app at once.
- The same reply may also go out on WhatsApp, but only through the existing channel rules
  (cfi.services.whatsapp_owner): the customer's own opt-in, the 24-hour window, and the approval gate.
  Nothing is sent here; a pending_approval request is created and an owner/admin approves it.
- When an approved improvement (Issue) whose evidence includes the complaint is resolved, the case is resolved
  and Rafiq tells the customer «اتصلّحت، جرّب تاني وقولنا» once, in the app and (through the gate) on WhatsApp.
- Customer messages are stored as data and never treated as instructions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import (
    FeedbackCase, FeedbackMessage, Issue, PortalCustomer, TenantSetting, WhatsAppContact,
)
from cfi.services import customer_portal
from cfi.services.audit import record_audit_event
from cfi.services.whatsapp_owner import WhatsAppError, request_message

FIXED_MESSAGE = "اتصلّحت، جرّب تاني وقولنا"
MAX_BODY = 2000
REPLY_ROLES = ("owner", "admin")
# Optional tenant setting "name:language" of an approved WhatsApp template used outside the 24-hour window.
TEMPLATE_SETTING = "whatsapp_case_template"
DONE_STATUSES = ("resolved", "closed")


class ThreadError(Exception):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _clean(body: str) -> str:
    body = (body or "").strip()
    if not body or len(body) > MAX_BODY:
        raise ThreadError("invalid_body")
    return body


def _add(db: Session, case: FeedbackCase, author: str, label: str, body: str) -> FeedbackMessage:
    row = FeedbackMessage(id=str(uuid4()), tenant_id=case.tenant_id, case_id=case.id, author=author,
                          author_label=label[:80], body=body, created_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    return row


def queue_whatsapp(db: Session, case: FeedbackCase, message: FeedbackMessage, actor: str) -> str:
    """Ask the WhatsApp channel to send this message. Returns a short note for the dashboard and thread.

    The request waits for owner/admin approval. Opt-in and the 24-hour window are checked by the channel."""
    if not case.portal_customer_id:
        note = "not_sent:anonymous"
    else:
        customer = db.query(PortalCustomer).filter_by(id=case.portal_customer_id, tenant_id=case.tenant_id).first()
        contact = (db.query(WhatsAppContact).filter_by(id=customer.whatsapp_contact_id, tenant_id=case.tenant_id).first()
                   if customer and customer.consent_contact and customer.whatsapp_contact_id else None)
        if contact is None:
            note = "not_sent:no_whatsapp_consent"
        else:
            note = _request(db, case, contact, message, actor, use_template=False)
            if note == "not_sent:window_closed_use_template":
                setting = db.query(TenantSetting).filter_by(tenant_id=case.tenant_id, key=TEMPLATE_SETTING).first()
                if setting and ":" in setting.value:
                    note = _request(db, case, contact, message, actor, use_template=True,
                                    template=tuple(setting.value.split(":", 1)))
    message.whatsapp_note = note
    return note


def _request(db: Session, case: FeedbackCase, contact: WhatsAppContact, message: FeedbackMessage, actor: str,
             use_template: bool, template: tuple[str, str] | None = None) -> str:
    try:
        with db.begin_nested():
            request = request_message(
                db, case.tenant_id, contact,
                text=None if use_template else message.body,
                template_name=template[0] if use_template and template else None,
                template_language=template[1] if use_template and template else "",
                idempotency_key=f"case-msg:{message.id}", actor=actor)
        message.whatsapp_message_id = request.id
        return "pending_approval"
    except WhatsAppError as exc:
        return f"not_sent:{exc.code}"[:60]


def staff_reply(db: Session, case: FeedbackCase, body: str, actor_role: str, actor: str,
                send_whatsapp: bool = True) -> FeedbackMessage:
    if actor_role not in REPLY_ROLES:
        raise ThreadError("owner_or_manager_required", 403)
    message = _add(db, case, "staff", "", _clean(body))
    if send_whatsapp:
        queue_whatsapp(db, case, message, actor)
    if case.status == "received":
        customer_portal.set_status(db, case, "in_progress", actor)
    record_audit_event(db, case.tenant_id, "portal.staff_replied", "feedback_case", case.id,
                       {"actor": actor, "whatsapp": message.whatsapp_note})
    return message


def customer_message(db: Session, case: FeedbackCase, body: str) -> FeedbackMessage:
    message = _add(db, case, "customer", "", _clean(body))
    record_audit_event(db, case.tenant_id, "portal.customer_replied", "feedback_case", case.id, {})
    return message


def messages(db: Session, case: FeedbackCase) -> list[FeedbackMessage]:
    return (db.query(FeedbackMessage).filter_by(tenant_id=case.tenant_id, case_id=case.id)
            .order_by(FeedbackMessage.created_at.asc()).limit(200).all())


def message_view(row: FeedbackMessage, include_delivery: bool = False) -> dict:
    view = {"id": row.id, "author": row.author, "body": row.body, "created_at": row.created_at.isoformat()}
    if include_delivery:
        view["whatsapp"] = row.whatsapp_note
    return view


def link_issue(db: Session, case: FeedbackCase, issue: Issue) -> None:
    if case.feedback_id not in (issue.evidence_ids or []):
        raise ThreadError("feedback_not_in_issue_evidence")
    case.issue_id = issue.id


def notify_fixed(db: Session, issue: Issue, actor: str) -> int:
    """Close the loop for every complaint behind an approved, resolved improvement. Idempotent per case."""
    if issue.status not in DONE_STATUSES or getattr(issue, "approval_status", "approved") != "approved":
        return 0
    evidence = [e for e in (issue.evidence_ids or []) if isinstance(e, str)]
    if not evidence:
        return 0
    cases = (db.query(FeedbackCase)
             .filter(FeedbackCase.tenant_id == issue.tenant_id, FeedbackCase.feedback_id.in_(evidence),
                     FeedbackCase.fixed_notified_at.is_(None))
             .all())
    now = datetime.now(timezone.utc)
    for case in cases:
        case.issue_id = case.issue_id or issue.id
        customer_portal.set_status(db, case, "resolved", actor)
        message = _add(db, case, "rafiq", "Rafiq", FIXED_MESSAGE)
        queue_whatsapp(db, case, message, actor)
        case.fixed_notified_at = now
        record_audit_event(db, issue.tenant_id, "portal.fixed_notified", "feedback_case", case.id,
                           {"issue_id": issue.id, "whatsapp": message.whatsapp_note})
    return len(cases)
