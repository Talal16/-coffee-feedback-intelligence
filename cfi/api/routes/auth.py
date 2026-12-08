"""Google sign-in routes and admin-managed identity allow-list.

Browser sessions use an httpOnly, Secure cookie (cfi_session). The dashboard and API may be
on different sites (for example two *.up.railway.app hosts, which are separate sites on the
Public Suffix List), so the session cookie is SameSite=None; Secure and the dashboard origin is
allow-listed in CORS with credentials. CSRF defence for state-changing requests does not rely on
SameSite: the caller must send X-CSRF-Token, which is an HMAC of the session token and is
returned only in the /auth/session JSON body. API keys are unaffected and keep their own path.
See docs/operations/GOOGLE_SIGN_IN.md for the deployment setup.
"""
import re
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import ROLE_RANK, TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import GoogleIdentity, Invitation
from cfi.db.session import get_db
from cfi.services import google_auth, invitations as invite_service
from cfi.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
GRANTABLE_ROLES = ("viewer", "analyst", "admin")


def _set_cookie(response, name: str, value: str, max_age: int, path: str = "/", samesite: str = "lax"):
    response.set_cookie(
        name, value, max_age=max_age, path=path, httponly=True, secure=True, samesite=samesite,
    )


def _require_configured() -> None:
    if not google_auth.is_configured():
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")


@router.get("/google/start")
def google_start(invite: str = ""):
    _require_configured()
    tx = google_auth.new_transaction()
    value = f"{tx['state']}.{tx['nonce']}.{tx['verifier']}"
    # Invalid and valid invite tokens start the same flow: validity is checked only in the callback.
    if invite and invite_service.TOKEN_RE.match(invite):
        value += f".{invite}"
    response = RedirectResponse(google_auth.authorization_url(tx), status_code=302)
    # Transaction cookie lives 10 minutes and only goes to the callback path.
    _set_cookie(response, google_auth.TX_COOKIE, value, max_age=600, path="/api/v1/auth/google")
    return response


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    db: Session = Depends(get_db),
):
    _require_configured()
    settings = get_settings()
    failure = RedirectResponse(f"{settings.cfi_dashboard_base_url}/?auth=failed", status_code=302)
    failure.delete_cookie(google_auth.TX_COOKIE, path="/api/v1/auth/google")

    tx_value = request.cookies.get(google_auth.TX_COOKIE, "")
    parts = tx_value.split(".")
    if len(parts) not in (3, 4) or not code or not state:
        return failure
    expected_state, nonce, verifier = parts[:3]
    invite_token = parts[3] if len(parts) == 4 else ""
    if not secrets.compare_digest(state, expected_state):
        return failure  # login CSRF: state does not match this browser's transaction

    try:
        id_token = google_auth.exchange_code(code, verifier)
        claims = google_auth.verify_id_token(id_token, nonce)
    except google_auth.GoogleAuthError:
        return failure

    if invite_token:
        # Invite acceptance: the verified email must equal the invited email, and the invite is
        # consumed atomically. Any failure returns the same redirect as every other failure.
        identity = invite_service.accept_invitation(db, invite_token, claims["email"])
        if identity is None:
            db.rollback()
            return failure
    else:
        matches = google_auth.find_active_identities(db, claims["email"])
        if len(matches) != 1:
            # Unknown, revoked, or allow-listed in several workspaces (ambiguous: fail closed).
            # The same redirect is used for every case so the allow-list is not revealed.
            return failure
        identity = matches[0]

    token, _csrf, expires_at = google_auth.create_session(db, identity)
    record_audit_event(db, identity.tenant_id, "auth.google_sign_in", "google_identity", identity.id, {
        "role": identity.role,
    })
    db.commit()

    response = RedirectResponse(f"{settings.cfi_dashboard_base_url}/", status_code=302)
    max_age = int((expires_at - datetime.now(timezone.utc)).total_seconds())
    _set_cookie(response, google_auth.SESSION_COOKIE, token, max_age=max_age, path="/", samesite="none")
    response.delete_cookie(google_auth.TX_COOKIE, path="/api/v1/auth/google")
    return response


@router.get("/session")
def session_info(request: Request, db: Session = Depends(get_db)):
    row = google_auth.load_session(db, request.cookies.get(google_auth.SESSION_COOKIE, ""))
    if row is None:
        raise HTTPException(status_code=401, detail="No active sign-in session")
    cookie_token = request.cookies.get(google_auth.SESSION_COOKIE, "")
    return {
        "tenant_id": row.tenant_id, "role": row.role, "email": row.email,
        "expires_at": row.expires_at, "csrf_token": google_auth.csrf_for(cookie_token),
    }


def _clear_session_cookies(response) -> None:
    response.delete_cookie(google_auth.SESSION_COOKIE, path="/", secure=True, samesite="none")


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    row = google_auth.load_session(db, request.cookies.get(google_auth.SESSION_COOKIE, ""))
    if row is None:
        response = JSONResponse({"signed_out": True})
        _clear_session_cookies(response)
        return response
    cookie_token = request.cookies.get(google_auth.SESSION_COOKIE, "")
    if not google_auth.csrf_matches(cookie_token, request.headers.get("x-csrf-token")):
        raise HTTPException(status_code=403, detail="CSRF check failed")
    google_auth.revoke_session(db, row)
    record_audit_event(db, row.tenant_id, "auth.session_revoked", "auth_session", row.id, {})
    db.commit()
    response = JSONResponse({"signed_out": True})
    _clear_session_cookies(response)
    return response


class IdentityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="viewer", min_length=1, max_length=20)


def _identity_view(row: GoogleIdentity) -> dict:
    return {
        "id": row.id, "email": row.email, "role": row.role,
        "created_at": row.created_at, "revoked": row.revoked_at is not None,
    }


def _require_identity_admin(principal: TenantPrincipal) -> None:
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")


@router.get("/identities")
def list_identities(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    rows = db.query(GoogleIdentity).filter_by(tenant_id=principal.tenant_id).order_by(GoogleIdentity.created_at).all()
    return {"items": [_identity_view(r) for r in rows]}


@router.post("/identities", status_code=201)
def create_identity(
    payload: IdentityCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Invalid email")
    if payload.role not in GRANTABLE_ROLES:
        raise HTTPException(status_code=422, detail="Unsupported role")
    if payload.role == "admin" and principal.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner may grant the admin role")
    # Only this tenant's rows are checked, so the response never reveals another workspace.
    if google_auth.find_active_identity_in_tenant(db, principal.tenant_id, email) is not None:
        raise HTTPException(status_code=409, detail="Identity already allowed")
    row = GoogleIdentity(
        id=str(uuid4()), tenant_id=principal.tenant_id, email=email,
        role=payload.role, created_by=principal.api_key_id or principal.role,
    )
    db.add(row)
    db.flush()
    record_audit_event(db, principal.tenant_id, "auth.identity_allowed", "google_identity", row.id, {
        "role": payload.role,
    })
    db.commit()
    return _identity_view(row)


@router.delete("/identities/{identity_id}")
def revoke_identity(
    identity_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    row = db.query(GoogleIdentity).filter_by(id=identity_id, tenant_id=principal.tenant_id).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Identity not found")
    if row.revoked_at is not None:
        raise HTTPException(status_code=409, detail="Identity already revoked")
    if row.role == "admin" and principal.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner may revoke an admin identity")
    sessions = google_auth.revoke_identity(db, row)
    record_audit_event(db, principal.tenant_id, "auth.identity_revoked", "google_identity", row.id, {
        "sessions_revoked": sessions,
    })
    db.commit()
    return {"revoked": True, "sessions_revoked": sessions}


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="viewer", min_length=1, max_length=20)
    expires_in_hours: int = Field(default=invite_service.DEFAULT_TTL_HOURS, ge=1, le=invite_service.MAX_TTL_HOURS)


def _invitation_view(row: Invitation) -> dict:
    return {
        "id": row.id, "email": row.email, "role": row.role,
        "status": invite_service.status_of(row),
        "created_at": row.created_at, "expires_at": row.expires_at,
        "used_at": row.used_at, "revoked_at": row.revoked_at,
    }


def _may_grant(principal: TenantPrincipal, role: str) -> bool:
    return role != "admin" or principal.role == "owner"


@router.get("/invitations")
def list_invitations(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    rows = db.query(Invitation).filter_by(tenant_id=principal.tenant_id).order_by(Invitation.created_at.desc()).all()
    return {"items": [_invitation_view(r) for r in rows]}


@router.post("/invitations", status_code=201)
def create_invitation(
    payload: InvitationCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Invalid email")
    if payload.role not in invite_service.INVITE_ROLES:
        raise HTTPException(status_code=422, detail="Unsupported role")
    if not _may_grant(principal, payload.role):
        raise HTTPException(status_code=403, detail="Only the owner may invite an admin")
    if google_auth.find_active_identity_in_tenant(db, principal.tenant_id, email) is not None:
        raise HTTPException(status_code=409, detail="Identity already allowed")
    row, token = invite_service.create_invitation(
        db, principal.tenant_id, email, payload.role, payload.expires_in_hours,
        created_by=principal.api_key_id or principal.role,
    )
    db.commit()
    settings = get_settings()
    # The raw token appears only in this response. Store it wherever the invitee can receive it.
    return {**_invitation_view(row), "invite_url": f"{settings.cfi_dashboard_base_url}/?invite={token}"}


@router.delete("/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    _require_identity_admin(principal)
    row = db.query(Invitation).filter_by(id=invitation_id, tenant_id=principal.tenant_id).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if invite_service.status_of(row) != "pending":
        raise HTTPException(status_code=409, detail="Only pending invitations can be revoked")
    if not _may_grant(principal, row.role):
        raise HTTPException(status_code=403, detail="Only the owner may revoke an admin invitation")
    invite_service.revoke_invitation(db, row)
    db.commit()
    return {"revoked": True}
