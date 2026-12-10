"""Owner WhatsApp channel: contacts with opt-in, the 24-hour window, the approval gate, sends, statuses.

Rules enforced here (routes call these functions; they do not decide policy themselves):
- No message to anyone without an explicit opt-in on that contact.
- Free-form text only inside the 24-hour customer-service window opened by the contact's last inbound
  message. Outside it, only an approved template may be sent.
- Marketing templates only to customer contacts who opted in. Team contacts get utility or authentication only.
- Every outbound message needs approval by an owner or admin, except standing rules that the owner
  enabled explicitly. Opt-in and template checks still apply to standing rules at every send.
- Inbound text from customers is stored as data. It is never treated as an instruction.
- Each send is rate-limited per tenant per hour and carries an idempotency key.
- Audit events never include message bodies or phone numbers.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import TenantSetting, WhatsAppContact, WhatsAppMessage, WhatsAppRule, WhatsAppTemplate
from cfi.services.audit import record_audit_event
from cfi.services.whatsapp_graph import CloudApiClient, GraphError

WINDOW = timedelta(hours=24)
MAX_TEXT = 4096
APPROVER_ROLES = ("owner", "admin")
TEAM_ROLES = ("owner", "admin", "analyst", "viewer")
KINDS = ("team", "customer")
RULE_KINDS = ("daily_brief", "reminder")
PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
NUMERIC_ID_RE = re.compile(r"^\d{6,20}$")
PHONE_ID_KEY = "whatsapp_phone_number_id"
WABA_ID_KEY = "whatsapp_waba_id"
SENT_STATES = ("sent", "delivered", "read")
STATUS_RANK = {"sent": 1, "delivered": 2, "read": 3}


class WhatsAppError(Exception):
    def __init__(self, code: str, http_status: int):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def normalize_phone(raw: str) -> str:
    compact = re.sub(r"[\s\-()]", "", raw or "")
    if not PHONE_RE.match(compact):
        raise WhatsAppError("invalid_phone", 422)
    return compact


def in_window(contact: WhatsAppContact, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if contact.last_inbound_at is None:
        return False
    return now - _aware(contact.last_inbound_at) < WINDOW


def _setting(db: Session, tenant_id: str, key: str) -> str | None:
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=key).one_or_none()
    return row.value if row else None


def get_channel_ids(db: Session, tenant_id: str) -> tuple[str | None, str | None]:
    return _setting(db, tenant_id, PHONE_ID_KEY), _setting(db, tenant_id, WABA_ID_KEY)


def _put_setting(db: Session, tenant_id: str, key: str, value: str) -> None:
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=key).one_or_none()
    if row is None:
        db.add(TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=key, value=value))
    else:
        row.value = value


def set_channel_ids(db: Session, tenant_id: str, phone_number_id: str, waba_id: str, actor: str) -> None:
    if not NUMERIC_ID_RE.match(phone_number_id or "") or not NUMERIC_ID_RE.match(waba_id or ""):
        raise WhatsAppError("invalid_channel_id", 422)
    # One phone-number ID maps to one workspace, so inbound webhooks can find the tenant.
    # The error is generic so it does not reveal which other workspace uses it.
    owner_of = db.query(TenantSetting).filter_by(key=PHONE_ID_KEY, value=phone_number_id).all()
    if any(row.tenant_id != tenant_id for row in owner_of):
        raise WhatsAppError("channel_unavailable", 409)
    _put_setting(db, tenant_id, PHONE_ID_KEY, phone_number_id)
    _put_setting(db, tenant_id, WABA_ID_KEY, waba_id)
    record_audit_event(db, tenant_id, "whatsapp.channel_configured", "whatsapp_channel", tenant_id, {"actor": actor})


def tenant_for_phone_number_id(db: Session, phone_number_id: str) -> str | None:
    row = db.query(TenantSetting).filter_by(key=PHONE_ID_KEY, value=phone_number_id).first()
    return row.tenant_id if row else None


def create_contact(db: Session, tenant_id: str, phone: str, display_name: str, kind: str,
                   team_role: str | None, actor_role: str, actor: str) -> WhatsAppContact:
    phone = normalize_phone(phone)
    if kind not in KINDS:
        raise WhatsAppError("invalid_kind", 422)
    if kind == "team":
        if team_role not in TEAM_ROLES:
            raise WhatsAppError("invalid_team_role", 422)
        if team_role == "owner" and actor_role != "owner":
            raise WhatsAppError("owner_role_required", 403)
        if team_role == "admin" and actor_role != "owner":
            raise WhatsAppError("owner_role_required", 403)
    else:
        team_role = None
    if db.query(WhatsAppContact).filter_by(tenant_id=tenant_id, phone_e164=phone).first():
        raise WhatsAppError("contact_exists", 409)
    row = WhatsAppContact(
        id=str(uuid4()), tenant_id=tenant_id, phone_e164=phone, display_name=display_name.strip()[:120],
        kind=kind, team_role=team_role, opt_in_status="none", created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "whatsapp.contact_created", "whatsapp_contact", row.id,
                       {"kind": kind, "team_role": team_role, "actor": actor})
    return row


def set_opt_in(db: Session, tenant_id: str, contact: WhatsAppContact, status: str, source: str,
               actor: str, now: datetime | None = None) -> WhatsAppContact:
    if status not in ("opted_in", "opted_out"):
        raise WhatsAppError("invalid_opt_in", 422)
    now = now or datetime.now(timezone.utc)
    contact.opt_in_status = status
    contact.opt_in_source = (source or "").strip()[:120]
    contact.opt_in_at = now
    record_audit_event(db, tenant_id, "whatsapp.opt_in_changed", "whatsapp_contact", contact.id,
                       {"status": status, "source": contact.opt_in_source, "actor": actor})
    return contact


def _template(db: Session, tenant_id: str, name: str, language: str) -> WhatsAppTemplate:
    row = db.query(WhatsAppTemplate).filter_by(tenant_id=tenant_id, name=name, language=language).one_or_none()
    if row is None or row.status != "APPROVED":
        raise WhatsAppError("template_not_approved", 409)
    return row


def _check_template_for_contact(db: Session, tenant_id: str, contact: WhatsAppContact,
                                name: str, language: str) -> None:
    template = _template(db, tenant_id, name, language)
    if template.category == "marketing" and contact.kind != "customer":
        raise WhatsAppError("marketing_only_to_customers", 409)
    if template.category == "marketing" and contact.opt_in_status != "opted_in":
        raise WhatsAppError("contact_not_opted_in", 409)


def request_message(db: Session, tenant_id: str, contact: WhatsAppContact, *, text: str | None,
                    template_name: str | None, template_language: str, idempotency_key: str,
                    actor: str, now: datetime | None = None) -> WhatsAppMessage:
    """Create a pending outbound message. Nothing is sent here; approval happens in decide_message."""
    now = now or datetime.now(timezone.utc)
    if not idempotency_key or len(idempotency_key) > 120:
        raise WhatsAppError("idempotency_key_required", 422)
    existing = db.query(WhatsAppMessage).filter_by(tenant_id=tenant_id, idempotency_key=idempotency_key).one_or_none()
    if existing is not None:
        return existing  # retries with the same key return the original request
    if (text is None) == (template_name is None):
        raise WhatsAppError("exactly_one_of_text_or_template", 422)
    if contact.opt_in_status != "opted_in":
        raise WhatsAppError("contact_not_opted_in", 409)
    if text is not None:
        if not text.strip() or len(text) > MAX_TEXT:
            raise WhatsAppError("invalid_text", 422)
        if not in_window(contact, now):
            raise WhatsAppError("window_closed_use_template", 409)
    else:
        _check_template_for_contact(db, tenant_id, contact, template_name, template_language)
    row = WhatsAppMessage(
        id=str(uuid4()), tenant_id=tenant_id, contact_id=contact.id, direction="out",
        kind="text" if text is not None else "template", body=text or "",
        template_name=template_name, status="pending_approval", idempotency_key=idempotency_key,
        requested_by=actor, created_at=now,
    )
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "whatsapp.message_requested", "whatsapp_message", row.id,
                       {"kind": row.kind, "contact_id": contact.id, "actor": actor})
    return row


def decide_message(db: Session, tenant_id: str, row: WhatsAppMessage, actor_role: str, actor: str,
                   approve: bool) -> WhatsAppMessage:
    if actor_role not in APPROVER_ROLES:
        raise WhatsAppError("approver_role_required", 403)
    # Conditional UPDATE: only one decision can move pending_approval -> approved/rejected.
    # A concurrent second decision matches zero rows and is refused.
    moved = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.id == row.id,
        WhatsAppMessage.tenant_id == tenant_id,
        WhatsAppMessage.status == "pending_approval",
    ).update({"status": "approved" if approve else "rejected", "decided_by": actor},
             synchronize_session=False)
    if moved != 1:
        raise WhatsAppError("already_decided", 409)
    db.refresh(row)
    record_audit_event(db, tenant_id, "whatsapp.message_decided", "whatsapp_message", row.id,
                       {"approved": approve, "actor": actor})
    return row


def _sent_in_last_hour(db: Session, tenant_id: str, now: datetime) -> int:
    since = now - timedelta(hours=1)
    rows = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.tenant_id == tenant_id,
        WhatsAppMessage.direction == "out",
        WhatsAppMessage.status.in_(SENT_STATES),
        WhatsAppMessage.sent_at >= since,
    ).count()
    return rows


def send_message(db: Session, tenant_id: str, row: WhatsAppMessage, client: CloudApiClient,
                 now: datetime | None = None) -> WhatsAppMessage:
    """Send an approved message through the Cloud API.

    Exactly one sender can move the row approved -> sending (conditional UPDATE). The claim is committed
    before the network call, so a concurrent second approval or send is refused instead of sending twice.
    A row left in `sending` after a crash is never re-sent automatically; it needs manual reconciliation.
    """
    now = now or datetime.now(timezone.utc)
    if row.status not in ("approved", "rule_approved"):
        raise WhatsAppError("not_approved", 409)
    contact = db.get(WhatsAppContact, row.contact_id)
    if contact is None or contact.tenant_id != tenant_id:
        raise WhatsAppError("contact_not_found", 404)
    phone_number_id, _ = get_channel_ids(db, tenant_id)
    if not phone_number_id:
        raise WhatsAppError("channel_not_configured", 503)
    if _sent_in_last_hour(db, tenant_id, now) >= get_settings().whatsapp_send_per_hour_limit:
        raise WhatsAppError("rate_limited", 429)

    claimed = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.id == row.id,
        WhatsAppMessage.tenant_id == tenant_id,
        WhatsAppMessage.status.in_(("approved", "rule_approved")),
    ).update({"status": "sending"}, synchronize_session=False)
    if claimed != 1:
        raise WhatsAppError("not_approved", 409)
    db.refresh(row)

    if contact.opt_in_status != "opted_in":
        row.status = "failed"
        row.error = "opt_in_withdrawn"
        db.commit()
        return row
    if row.kind == "text" and not in_window(contact, now):
        row.status = "failed"
        row.error = "window_closed"
        db.commit()
        return row
    db.commit()  # the claim is durable before any network call

    to_digits = contact.phone_e164.lstrip("+")
    try:
        if row.kind == "text":
            result = client.send_text(phone_number_id, to_digits, row.body)
        else:
            language = _language_for(db, tenant_id, row.template_name)
            result = client.send_template(phone_number_id, to_digits, row.template_name, language)
    except GraphError as exc:
        row.status = "failed"
        row.error = str(exc)[:200]
        record_audit_event(db, tenant_id, "whatsapp.message_failed", "whatsapp_message", row.id,
                           {"reason": row.error})
        db.commit()
        return row
    row.status = "sent"
    row.wa_message_id = result.wa_message_id
    row.sent_at = now
    record_audit_event(db, tenant_id, "whatsapp.message_sent", "whatsapp_message", row.id,
                       {"kind": row.kind, "contact_id": contact.id})
    db.commit()
    return row


def _language_for(db: Session, tenant_id: str, name: str) -> str:
    row = db.query(WhatsAppTemplate).filter_by(tenant_id=tenant_id, name=name, status="APPROVED").first()
    if row is None:
        raise WhatsAppError("template_not_approved", 409)
    return row.language


def sync_templates(db: Session, tenant_id: str, client: CloudApiClient, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    _, waba_id = get_channel_ids(db, tenant_id)
    if not waba_id:
        raise WhatsAppError("channel_not_configured", 503)
    try:
        rows = client.list_templates(waba_id)
    except GraphError as exc:
        raise WhatsAppError(str(exc)[:60], 502) from exc
    count = 0
    for item in rows:
        name, language = item.get("name"), item.get("language")
        if not isinstance(name, str) or not isinstance(language, str):
            continue
        category = str(item.get("category", "")).lower()
        status = str(item.get("status", "")).upper()
        row = db.query(WhatsAppTemplate).filter_by(tenant_id=tenant_id, name=name, language=language).one_or_none()
        if row is None:
            row = WhatsAppTemplate(id=str(uuid4()), tenant_id=tenant_id, name=name, language=language,
                                   category=category, status=status, synced_at=now)
            db.add(row)
        else:
            row.category, row.status, row.synced_at = category, status, now
        count += 1
    record_audit_event(db, tenant_id, "whatsapp.templates_synced", "whatsapp_channel", tenant_id, {"count": count})
    return count


def create_rule(db: Session, tenant_id: str, contact: WhatsAppContact, kind: str, template_name: str,
                actor_role: str, actor: str) -> WhatsAppRule:
    if actor_role != "owner":
        raise WhatsAppError("owner_role_required", 403)
    if kind not in RULE_KINDS:
        raise WhatsAppError("invalid_rule_kind", 422)
    row = WhatsAppRule(id=str(uuid4()), tenant_id=tenant_id, contact_id=contact.id, kind=kind,
                       template_name=template_name, enabled=False, created_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "whatsapp.rule_created", "whatsapp_rule", row.id,
                       {"kind": kind, "actor": actor})
    return row


def enable_rule(db: Session, tenant_id: str, rule: WhatsAppRule, contact: WhatsAppContact,
                actor_role: str, actor: str, now: datetime | None = None) -> WhatsAppRule:
    """Owner-only. A standing rule still needs opt-in and an approved template at every send."""
    if actor_role != "owner":
        raise WhatsAppError("owner_role_required", 403)
    if contact.opt_in_status != "opted_in":
        raise WhatsAppError("contact_not_opted_in", 409)
    _check_template_for_contact(db, tenant_id, contact, rule.template_name,
                                _language_for(db, tenant_id, rule.template_name))
    rule.enabled = True
    rule.enabled_by = actor
    rule.enabled_at = now or datetime.now(timezone.utc)
    record_audit_event(db, tenant_id, "whatsapp.rule_enabled", "whatsapp_rule", rule.id, {"actor": actor})
    return rule


def run_enabled_rules(db: Session, tenant_id: str, client: CloudApiClient, now: datetime | None = None) -> dict:
    """Send each enabled rule at most once per UTC day. Not scheduled automatically in this change."""
    now = now or datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    summary = {"sent": 0, "skipped": 0, "failed": 0}
    for rule in db.query(WhatsAppRule).filter_by(tenant_id=tenant_id, enabled=True).all():
        already = db.query(WhatsAppMessage).filter(
            WhatsAppMessage.tenant_id == tenant_id,
            WhatsAppMessage.idempotency_key == f"rule:{rule.id}:{day_start.date().isoformat()}",
        ).first()
        if already is not None:
            summary["skipped"] += 1
            continue
        contact = db.get(WhatsAppContact, rule.contact_id)
        if contact is None or contact.opt_in_status != "opted_in":
            summary["skipped"] += 1
            continue
        try:
            language = _language_for(db, tenant_id, rule.template_name)
            _check_template_for_contact(db, tenant_id, contact, rule.template_name, language)
        except WhatsAppError:
            summary["skipped"] += 1
            continue
        row = WhatsAppMessage(
            id=str(uuid4()), tenant_id=tenant_id, contact_id=contact.id, direction="out", kind="template",
            body="", template_name=rule.template_name, status="rule_approved",
            idempotency_key=f"rule:{rule.id}:{day_start.date().isoformat()}", requested_by=f"rule:{rule.id}",
            decided_by=rule.enabled_by, created_at=now,
        )
        db.add(row)
        db.flush()
        send_message(db, tenant_id, row, client, now)
        summary["sent" if row.status == "sent" else "failed"] += 1
    return summary


def handle_status_update(db: Session, tenant_id: str, wa_message_id: str, status: str) -> bool:
    """Apply a delivery status from Meta. Statuses only move forward (sent -> delivered -> read)."""
    row = db.query(WhatsAppMessage).filter_by(tenant_id=tenant_id, wa_message_id=wa_message_id).first()
    if row is None:
        return False
    if status == "failed":
        row.status = "failed"
        row.error = "delivery_failed"
        return True
    if status in STATUS_RANK and STATUS_RANK[status] > STATUS_RANK.get(row.status, 0):
        row.status = status
    return True


def handle_inbound(db: Session, tenant_id: str, from_phone: str, text: str, wa_message_id: str,
                   now: datetime | None = None) -> WhatsAppMessage | None:
    """Store an inbound message. Only known contacts are accepted; the text is data, never a command."""
    now = now or datetime.now(timezone.utc)
    phone = "+" + from_phone.lstrip("+") if from_phone else ""
    contact = db.query(WhatsAppContact).filter_by(tenant_id=tenant_id, phone_e164=phone).one_or_none() if PHONE_RE.match(phone) else None
    if contact is None:
        sender_hash = hashlib.sha256(phone.encode()).hexdigest()[:12]
        record_audit_event(db, tenant_id, "whatsapp.unknown_sender", "whatsapp_channel", tenant_id,
                           {"sender_hash": sender_hash})
        return None
    if db.query(WhatsAppMessage).filter_by(tenant_id=tenant_id, wa_message_id=wa_message_id).first():
        return None  # Meta retries: the message was already stored
    contact.last_inbound_at = now
    row = WhatsAppMessage(
        id=str(uuid4()), tenant_id=tenant_id, contact_id=contact.id, direction="in", kind="text",
        body=(text or "")[:MAX_TEXT], status="received", wa_message_id=wa_message_id,
        requested_by=f"contact:{contact.id}", created_at=now,
    )
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "whatsapp.inbound_received", "whatsapp_message", row.id,
                       {"contact_kind": contact.kind, "team_role": contact.team_role})
    return row
