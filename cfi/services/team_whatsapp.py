"""Team WhatsApp security: first-contact verification, role-limited answers, an hourly cap, and a one-tap stop.

Design rules:
- Message text is never passed to a model or treated as a command. It is matched against a fixed list
  of keywords. Anything else gets the fixed help text. This is the prompt-injection guard.
- Replies are fixed text built from counts in the tenant's own data. No customer text is echoed back.
- Verification codes are shown to the owner once, stored only as an HMAC, expire after 10 minutes,
  and lock after 5 wrong attempts. The owner gives the code to the team member; the agent never asks for it.
- Unknown numbers are ignored and recorded in the audit log by a short hash, never the full number.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import Feedback, Issue, WhatsAppContact
from cfi.services.audit import record_audit_event

CODE_TTL = timedelta(minutes=10)
MAX_VERIFY_ATTEMPTS = 5
HOURLY_CAP = 30
HOUR = timedelta(hours=1)

# Fixed keywords only. Matching is exact after trimming and lowercasing.
KEYWORDS = {
    "summary": "summary", "ملخص": "summary",
    "feedback": "feedback", "ملاحظات": "feedback",
    "issues": "issues", "مشكلات": "issues", "مشاكل": "issues",
    "analysis": "analysis", "تحليل": "analysis",
    "stop": "stop", "إيقاف": "stop", "ايقاف": "stop",
    "help": "help", "مساعدة": "help",
}

# Read intents each role may ask for. Stop and help are open to every verified member.
ROLE_INTENTS = {
    "viewer": {"summary"},
    "analyst": {"summary", "feedback", "issues"},
    "admin": {"summary", "feedback", "issues", "analysis"},
    "owner": {"summary", "feedback", "issues", "analysis"},
}

HELP_TEXT = (
    "Rafiq team: reply with one word: summary, feedback, issues, analysis, stop.\n"
    "Requests for the owner: request task <branch> <title> · request remind <branch|all>.\n"
    "رفيق للفريق: اكتب كلمة واحدة: ملخص، ملاحظات، مشكلات، تحليل، إيقاف.\n"
    "طلبات للمالك: طلب مهمة <الفرع> <العنوان> · طلب تذكير <الفرع|الكل>."
)
DENIED_TEXT = (
    "Your role does not include that. Reply help for the list.\n"
    "دورك لا يسمح بهذا. اكتب مساعدة لعرض القائمة."
)
STOPPED_TEXT = (
    "Rafiq messages are stopped for your number. Ask the owner to re-verify you.\n"
    "تم إيقاف رسائل رفيق لرقمك. اطلب من المالك إعادة التحقق منك."
)
VERIFY_PROMPT_TEXT = (
    "Send the verification code your owner gave you.\n"
    "أرسل كود التحقق الذي أعطاك إياه المالك."
)
VERIFIED_TEXT = (
    "Verified. Reply help for the list.\n"
    "تم التحقق. اكتب مساعدة لعرض القائمة."
)
VERIFY_FAILED_TEXT = (
    "That code is not valid. Ask the owner for a new one.\n"
    "هذا الكود غير صالح. اطلب من المالك كوداً جديداً."
)


def normalize(text: str) -> str:
    return (text or "").strip().lower()


def looks_like_code(text: str) -> bool:
    """True for a text that is only a 6-digit verification code, so it is not stored in plain text."""
    value = (text or "").strip()
    return len(value) == 6 and value.isdigit()


def intent_for(text: str) -> str | None:
    return KEYWORDS.get(normalize(text))


def _hmac_key() -> bytes:
    key = get_settings().whatsapp_app_secret
    if not key:
        raise RuntimeError("whatsapp_app_secret is required for team verification codes")
    return key.encode()


def hash_code(code: str) -> str:
    return hmac.new(_hmac_key(), code.encode(), hashlib.sha256).hexdigest()


def issue_code(db: Session, tenant_id: str, contact: WhatsAppContact, actor: str,
               now: datetime | None = None) -> str:
    """Create a one-time code for a team contact. Returned once so the owner can pass it on; stored only as HMAC."""
    if contact.kind != "team":
        raise ValueError("verification_codes_are_for_team_members_only")
    now = now or datetime.now(timezone.utc)
    code = f"{secrets.randbelow(10**6):06d}"
    contact.verify_code_hash = hash_code(code)
    contact.verify_expires_at = now + CODE_TTL
    contact.verify_attempts = 0
    contact.verified_at = None
    contact.team_active = True
    record_audit_event(db, tenant_id, "team_whatsapp.code_issued", "whatsapp_contact", contact.id,
                       {"actor": actor})
    return code


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def try_verify(db: Session, tenant_id: str, contact: WhatsAppContact, text: str,
               now: datetime | None = None) -> bool:
    """Check a code sent by the team member. Locks after MAX_VERIFY_ATTEMPTS wrong tries."""
    now = now or datetime.now(timezone.utc)
    if contact.verified_at is not None or not contact.verify_code_hash or not contact.verify_expires_at:
        return False
    if _aware(contact.verify_expires_at) < now or contact.verify_attempts >= MAX_VERIFY_ATTEMPTS:
        return False
    contact.verify_attempts += 1
    supplied = normalize(text)
    if hmac.compare_digest(hash_code(supplied) if supplied else "", contact.verify_code_hash):
        contact.verified_at = now
        contact.verify_code_hash = None
        contact.verify_expires_at = None
        record_audit_event(db, tenant_id, "team_whatsapp.verified", "whatsapp_contact", contact.id, {})
        return True
    record_audit_event(db, tenant_id, "team_whatsapp.verify_failed", "whatsapp_contact", contact.id,
                       {"attempts": contact.verify_attempts})
    return False


def within_cap(contact: WhatsAppContact, now: datetime | None = None) -> bool:
    """Counts inbound team messages per rolling hour. Returns False once the cap is reached."""
    now = now or datetime.now(timezone.utc)
    if contact.hour_window_start is None or now - _aware(contact.hour_window_start) >= HOUR:
        contact.hour_window_start = now
        contact.hour_window_count = 0
    if contact.hour_window_count >= HOURLY_CAP:
        return False
    contact.hour_window_count += 1
    return True


def _counts(db: Session, tenant_id: str) -> dict:
    feedback = db.query(func.count(Feedback.id)).filter(
        Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated").scalar() or 0
    open_issues = db.query(func.count(Issue.id)).filter(
        Issue.tenant_id == tenant_id, Issue.status != "closed").scalar() or 0
    return {"feedback": int(feedback), "open_issues": int(open_issues)}


def reply_for(db: Session, tenant_id: str, contact: WhatsAppContact, text: str) -> str:
    """Fixed-text answer for a verified, active member. Never runs the message text as a command."""
    if not contact.team_active:
        return STOPPED_TEXT
    intent = intent_for(text)
    if intent is None or intent == "help":
        return HELP_TEXT
    if intent == "stop":
        contact.team_active = False
        return STOPPED_TEXT
    role = contact.team_role or "viewer"
    if intent not in ROLE_INTENTS.get(role, set()):
        return DENIED_TEXT
    if intent == "analysis":
        return "Open the dashboard for the latest analysis.\nافتح لوحة التحكم لأحدث تحليل."
    counts = _counts(db, tenant_id)
    if intent == "summary":
        return (f"Validated feedback: {counts['feedback']}. Open issues: {counts['open_issues']}.\n"
                f"الملاحظات المعتمدة: {counts['feedback']}. المشكلات المفتوحة: {counts['open_issues']}.")
    if intent == "feedback":
        return f"Validated feedback: {counts['feedback']}.\nالملاحظات المعتمدة: {counts['feedback']}."
    return f"Open issues: {counts['open_issues']}.\nالمشكلات المفتوحة: {counts['open_issues']}."


def stop_member(db: Session, tenant_id: str, contact: WhatsAppContact, actor: str) -> None:
    """Owner one-tap stop: no more replies to this member until re-verified."""
    contact.team_active = False
    record_audit_event(db, tenant_id, "team_whatsapp.stopped", "whatsapp_contact", contact.id,
                       {"actor": actor})


def team_contact_for(db: Session, tenant_id: str, from_phone: str) -> WhatsAppContact | None:
    phone = "+" + from_phone.lstrip("+") if from_phone else ""
    if not phone:
        return None
    return db.query(WhatsAppContact).filter_by(tenant_id=tenant_id, phone_e164=phone, kind="team").one_or_none()


def handle_team_message(db: Session, tenant_id: str, contact: WhatsAppContact, text: str,
                        now: datetime | None = None) -> str | None:
    """Decide the reply for one inbound team message. Returns None when nothing should be sent."""
    now = now or datetime.now(timezone.utc)
    contact.last_inbound_at = now
    if contact.verified_at is None:
        if try_verify(db, tenant_id, contact, text, now):
            return VERIFIED_TEXT
        return VERIFY_FAILED_TEXT if contact.verify_code_hash else VERIFY_PROMPT_TEXT
    if not within_cap(contact, now):
        record_audit_event(db, tenant_id, "team_whatsapp.rate_limited", "whatsapp_contact", contact.id, {})
        return None
    if contact.team_active:
        request_body = _request_body(text)
        if request_body is not None:
            if (contact.team_role or "viewer") not in WRITE_ROLES:
                return DENIED_TEXT
            if not request_body:
                return HELP_TEXT
            create_write_request(db, tenant_id, contact, request_body, now)
            return REQUEST_SAVED_TEXT
    reply = reply_for(db, tenant_id, contact, text)
    record_audit_event(db, tenant_id, "team_whatsapp.answered", "whatsapp_contact", contact.id,
                       {"intent": intent_for(text) or "unknown"})
    return reply


# --- Write requests: data only, decided by the owner, never executed here --------------

REQUEST_PREFIXES = ("request ", "طلب ")
WRITE_ROLES = {"analyst", "admin", "owner"}
MAX_REQUEST_CHARS = 500
REQUEST_SAVED_TEXT = (
    "Request saved for the owner to approve. Nothing runs until then.\n"
    "تم حفظ الطلب لموافقة المالك. لن يُنفَّذ شيء قبل ذلك."
)


class RequestError(Exception):
    def __init__(self, code: str, http_status: int):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _request_body(text: str) -> str | None:
    """Return the request text if the message starts with a request prefix, else None."""
    raw = (text or "").strip()
    lowered = raw.lower()
    for prefix in REQUEST_PREFIXES:
        if lowered.startswith(prefix):
            return raw[len(prefix):].strip()[:MAX_REQUEST_CHARS]
    return None


def create_write_request(db: Session, tenant_id: str, contact: WhatsAppContact, body: str,
                         now: datetime | None = None):
    from cfi.db.models import WhatsAppTeamRequest
    now = now or datetime.now(timezone.utc)
    from cfi.services import secretary
    action, args = secretary.parse(body)
    row = WhatsAppTeamRequest(id=str(uuid4()), tenant_id=tenant_id, contact_id=contact.id,
                              body=body, status="pending", created_at=now, action=action, action_args=args)
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "team_whatsapp.request_created", "whatsapp_team_request", row.id,
                       {"chars": len(body), "action": action})
    return row


def decide_write_request(db: Session, tenant_id: str, request_id: str, approve: bool, actor_role: str,
                         actor: str, now: datetime | None = None):
    """Owner decision. Conditional update so a request can be decided once.

    Approval itself runs nothing; the caller then runs cfi.services.secretary.execute, which only knows the
    whitelisted actions (create_task, send_reminder) and runs each request at most once."""
    from cfi.db.models import WhatsAppTeamRequest
    if actor_role != "owner":
        raise RequestError("owner_role_required", 403)
    now = now or datetime.now(timezone.utc)
    moved = db.query(WhatsAppTeamRequest).filter(
        WhatsAppTeamRequest.id == request_id, WhatsAppTeamRequest.tenant_id == tenant_id,
        WhatsAppTeamRequest.status == "pending",
    ).update({"status": "approved" if approve else "rejected", "decided_by": actor, "decided_at": now},
             synchronize_session=False)
    if moved != 1:
        exists = db.query(WhatsAppTeamRequest.id).filter_by(id=request_id, tenant_id=tenant_id).first()
        raise RequestError("already_decided" if exists else "request_not_found", 409 if exists else 404)
    record_audit_event(db, tenant_id, "team_whatsapp.request_decided", "whatsapp_team_request", request_id,
                       {"approved": approve, "actor": actor})
    return db.query(WhatsAppTeamRequest).filter_by(id=request_id, tenant_id=tenant_id).one()
