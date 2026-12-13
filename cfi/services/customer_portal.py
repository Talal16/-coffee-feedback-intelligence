"""Customer portal: optional registration, followable feedback cases, and photo attachments.

Rules enforced here:
- Anonymous feedback always works. Registration is optional and needs explicit consent to store the data;
  consent to be contacted is a separate, optional choice. A WhatsApp opt-in is recorded only from that choice.
- Customers authenticate with random secrets held on their device (a per-feedback receipt, and a customer
  token if they registered). Only SHA-256 hashes are stored.
- Photos are decoded and re-encoded as JPEG (EXIF, including location, is dropped). Size and count are capped.
- Customer text is stored as data. It is never treated as an instruction.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageOps
from sqlalchemy import or_
from sqlalchemy.orm import Session

from cfi.db.models import (
    Feedback, FeedbackAttachment, FeedbackCase, PortalCustomer, QRTarget, WhatsAppContact,
)
from cfi.services.audit import record_audit_event

STATUSES = ("received", "in_progress", "resolved")
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PHOTOS_PER_CASE = 3
MAX_PHOTO_SIDE = 1600
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")
PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
CUSTOMER_REF_PREFIX = "portal:"


class PortalError(Exception):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def business_key(tenant_id: str) -> str:
    """Stable, non-reversible key the portal uses to keep one device session per business."""
    return hashlib.sha256(f"cfi-portal:{tenant_id}".encode()).hexdigest()[:20]


def normalize_phone(raw: str) -> str:
    compact = re.sub(r"[\s\-()]", "", raw or "")
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    if re.fullmatch(r"01\d{9}", compact):  # Egyptian mobile written locally
        compact = "+20" + compact[1:]
    if not PHONE_RE.match(compact):
        raise PortalError("invalid_phone")
    return compact


def customer_for_token(db: Session, tenant_id: str, token: str | None) -> PortalCustomer | None:
    if not token or len(token) > 200:
        return None
    return db.query(PortalCustomer).filter_by(tenant_id=tenant_id, token_hash=_hash(token)).first()


def register(db: Session, tenant_id: str, *, name: str, phone: str | None, email: str | None,
             consent_store: bool, consent_contact: bool) -> tuple[PortalCustomer, str]:
    if not consent_store:
        raise PortalError("consent_required")
    name = (name or "").strip()
    if not 1 <= len(name) <= 120:
        raise PortalError("invalid_name")
    phone = normalize_phone(phone) if phone and phone.strip() else None
    email = (email or "").strip().lower() or None
    if email and not EMAIL_RE.match(email):
        raise PortalError("invalid_email")
    if not phone and not email:
        raise PortalError("phone_or_email_required")
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = PortalCustomer(id=str(uuid4()), tenant_id=tenant_id, display_name=name, phone_e164=phone,
                         email=email, consent_store=True, consent_contact=bool(consent_contact),
                         consent_at=now, token_hash=_hash(token), created_at=now)
    db.add(row)
    db.flush()
    if phone and consent_contact:
        row.whatsapp_contact_id = _whatsapp_opt_in(db, tenant_id, phone, name, now)
    record_audit_event(db, tenant_id, "portal.customer_registered", "portal_customer", row.id,
                       {"has_phone": bool(phone), "has_email": bool(email),
                        "consent_contact": bool(consent_contact)})
    return row, token


def _whatsapp_opt_in(db: Session, tenant_id: str, phone: str, name: str, now: datetime) -> str | None:
    """Record the customer's own consent as a WhatsApp opt-in. Never touches a team contact."""
    contact = db.query(WhatsAppContact).filter_by(tenant_id=tenant_id, phone_e164=phone).first()
    if contact is None:
        contact = WhatsAppContact(id=str(uuid4()), tenant_id=tenant_id, phone_e164=phone,
                                  display_name=name[:120], kind="customer", opt_in_status="none",
                                  created_at=now)
        db.add(contact)
        db.flush()
    if contact.kind != "customer":
        return None
    contact.opt_in_status = "opted_in"
    contact.opt_in_source = "customer_portal_consent"
    contact.opt_in_at = now
    record_audit_event(db, tenant_id, "whatsapp.opt_in_changed", "whatsapp_contact", contact.id,
                       {"status": "opted_in", "source": "customer_portal_consent", "actor": "customer"})
    return contact.id


def forget(db: Session, customer: PortalCustomer) -> None:
    """Customer withdraws consent: contact details are erased and the WhatsApp opt-in is withdrawn.
    Their feedback stays, anonymised (cases are unlinked)."""
    if customer.whatsapp_contact_id:
        contact = db.query(WhatsAppContact).filter_by(id=customer.whatsapp_contact_id,
                                                      tenant_id=customer.tenant_id).first()
        if contact is not None and contact.kind == "customer":
            contact.opt_in_status = "opted_out"
            contact.opt_in_source = "customer_portal_withdrawn"
            contact.opt_in_at = datetime.now(timezone.utc)
    db.query(FeedbackCase).filter_by(tenant_id=customer.tenant_id, portal_customer_id=customer.id).update(
        {"portal_customer_id": None}, synchronize_session=False)
    db.query(Feedback).filter_by(tenant_id=customer.tenant_id,
                                 customer_ref=CUSTOMER_REF_PREFIX + customer.id).update(
        {"customer_ref": None}, synchronize_session=False)
    record_audit_event(db, customer.tenant_id, "portal.customer_forgotten", "portal_customer", customer.id, {})
    db.delete(customer)


def open_case(db: Session, target: QRTarget, feedback_id: str,
              customer: PortalCustomer | None) -> tuple[FeedbackCase, str]:
    receipt = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    case = FeedbackCase(id=str(uuid4()), tenant_id=target.tenant_id, feedback_id=feedback_id,
                        qr_target_id=target.id, portal_customer_id=customer.id if customer else None,
                        receipt_hash=_hash(receipt), status="received", status_updated_at=now, created_at=now)
    db.add(case)
    db.flush()
    return case, receipt


def cases_for(db: Session, tenant_id: str, customer: PortalCustomer | None,
              receipts: list[str]) -> list[FeedbackCase]:
    hashes = [_hash(r) for r in receipts[:100] if isinstance(r, str) and 0 < len(r) <= 200]
    query = db.query(FeedbackCase).filter(FeedbackCase.tenant_id == tenant_id)
    conditions = []
    if hashes:
        conditions.append(FeedbackCase.receipt_hash.in_(hashes))
    if customer is not None:
        conditions.append(FeedbackCase.portal_customer_id == customer.id)
    if not conditions:
        return []
    return query.filter(or_(*conditions)).order_by(FeedbackCase.created_at.desc()).limit(100).all()


def case_for_customer(db: Session, tenant_id: str, case_id: str, customer: PortalCustomer | None,
                      receipt: str | None) -> FeedbackCase:
    case = db.query(FeedbackCase).filter_by(id=case_id, tenant_id=tenant_id).first()
    if case is None:
        raise PortalError("not_found", 404)
    by_receipt = bool(receipt) and len(receipt) <= 200 and secrets.compare_digest(case.receipt_hash, _hash(receipt))
    by_customer = customer is not None and case.portal_customer_id == customer.id
    if not (by_receipt or by_customer):
        raise PortalError("not_found", 404)  # same answer as a missing case: no probing
    return case


def normalize_photo(raw: bytes) -> bytes:
    if not raw:
        raise PortalError("empty_file")
    if len(raw) > MAX_PHOTO_BYTES:
        raise PortalError("file_too_large", 413)
    try:
        probe = Image.open(BytesIO(raw))
        if probe.format not in ("JPEG", "PNG", "WEBP") or probe.width * probe.height > 40_000_000:
            raise PortalError("unsupported_type", 415)
        probe.verify()
        image = Image.open(BytesIO(raw))
        image.load()
    except PortalError:
        raise
    except Exception as exc:
        raise PortalError("invalid_image") from exc
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
    out = BytesIO()
    image.save(out, format="JPEG", quality=82, optimize=True)  # no exif= argument: metadata is dropped
    return out.getvalue()


def add_photo(db: Session, case: FeedbackCase, raw: bytes) -> FeedbackAttachment:
    count = db.query(FeedbackAttachment).filter_by(tenant_id=case.tenant_id, case_id=case.id).count()
    if count >= MAX_PHOTOS_PER_CASE:
        raise PortalError("too_many_photos", 409)
    data = normalize_photo(raw)
    row = FeedbackAttachment(id=str(uuid4()), tenant_id=case.tenant_id, case_id=case.id,
                             content_type="image/jpeg", data=data, size_bytes=len(data),
                             created_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    record_audit_event(db, case.tenant_id, "portal.photo_added", "feedback_case", case.id,
                       {"size_bytes": len(data)})
    return row


def set_status(db: Session, case: FeedbackCase, status: str, actor: str) -> FeedbackCase:
    if status not in STATUSES:
        raise PortalError("invalid_status")
    if case.status != status:
        case.status = status
        case.status_updated_at = datetime.now(timezone.utc)
        record_audit_event(db, case.tenant_id, "portal.case_status_changed", "feedback_case", case.id,
                           {"status": status, "actor": actor})
    return case


def case_view(db: Session, case: FeedbackCase) -> dict:
    """What the customer sees for one feedback. Never includes other customers' data or internal fields."""
    fb = db.query(Feedback).filter_by(id=case.feedback_id, tenant_id=case.tenant_id).first()
    photos = db.query(FeedbackAttachment.id).filter_by(tenant_id=case.tenant_id, case_id=case.id).count()
    return {
        "id": case.id,
        "status": case.status,
        "status_updated_at": case.status_updated_at.isoformat(),
        "created_at": case.created_at.isoformat(),
        "rating": fb.rating if fb else None,
        "text": fb.text if fb else "",
        "photos": photos,
    }
