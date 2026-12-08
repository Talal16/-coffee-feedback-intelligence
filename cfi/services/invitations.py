"""Invitations for Google sign-in. Tokens are random, stored only as SHA-256 hashes, single-use,
expiring, revocable, and bound to the invited email and role.

Acceptance happens in the Google callback: the signed-in email must be verified and equal to the
invited email. Consuming an invite is a conditional UPDATE, so two concurrent accepts cannot both
succeed. Every failure is reported the same way by the caller, so an attacker cannot tell
invalid, expired, used and revoked invites apart.
"""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.orm import Session

from cfi.db.models import GoogleIdentity, Invitation
from cfi.services.audit import record_audit_event

INVITE_ROLES = ("viewer", "analyst", "admin")
DEFAULT_TTL_HOURS = 72
MAX_TTL_HOURS = 168
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,100}$")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def status_of(row: Invitation, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    if row.revoked_at is not None:
        return "revoked"
    if row.used_at is not None:
        return "used"
    if _aware(row.expires_at) <= now:
        return "expired"
    return "pending"


def create_invitation(db: Session, tenant_id: str, email: str, role: str, ttl_hours: int, created_by: str):
    """Return (row, raw_token). The raw token is shown once and never stored."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = Invitation(
        id=str(uuid4()), tenant_id=tenant_id, email=email.strip().lower(), role=role,
        token_hash=_hash(token), created_by=created_by, created_at=now,
        expires_at=now + timedelta(hours=min(max(ttl_hours, 1), MAX_TTL_HOURS)),
    )
    db.add(row)
    db.flush()
    record_audit_event(db, tenant_id, "auth.invitation_created", "invitation", row.id, {
        "role": role, "expires_at": row.expires_at.isoformat(),
    })
    return row, token


def accept_invitation(db: Session, token: str, verified_email: str) -> GoogleIdentity | None:
    """Consume the invite for this verified email and create the tenant identity. None on any failure."""
    if not TOKEN_RE.match(token or ""):
        return None
    row = db.query(Invitation).filter_by(token_hash=_hash(token)).one_or_none()
    if row is None or status_of(row) != "pending":
        return None
    if row.email != verified_email.strip().lower():
        return None
    existing = (
        db.query(GoogleIdentity)
        .filter_by(tenant_id=row.tenant_id, email=row.email, revoked_at=None)
        .one_or_none()
    )
    if existing is not None:
        return None  # already a member: never change an existing role through an invite
    now = datetime.now(timezone.utc)
    # Atomic single-use claim: only one concurrent request can flip used_at from NULL.
    claimed = db.execute(
        update(Invitation)
        .where(Invitation.id == row.id, Invitation.used_at.is_(None), Invitation.revoked_at.is_(None))
        .values(used_at=now)
    )
    if claimed.rowcount != 1:
        return None
    identity = GoogleIdentity(
        id=str(uuid4()), tenant_id=row.tenant_id, email=row.email, role=row.role,
        created_by=f"invitation:{row.id}",
    )
    db.add(identity)
    db.flush()
    row.identity_id = identity.id
    record_audit_event(db, row.tenant_id, "auth.invitation_accepted", "invitation", row.id, {
        "role": row.role,
    })
    return identity


def revoke_invitation(db: Session, row: Invitation) -> None:
    row.revoked_at = datetime.now(timezone.utc)
    record_audit_event(db, row.tenant_id, "auth.invitation_revoked", "invitation", row.id, {})
