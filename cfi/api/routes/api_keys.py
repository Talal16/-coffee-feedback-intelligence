"""Tenant API key lifecycle management; raw secrets are returned only once."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import APIKey, BusinessBranch
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event

router = APIRouter(prefix="/api-keys", tags=["api-keys"])
ROLES = {"owner", "admin", "analyst", "viewer"}


class APIKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="analyst", min_length=1, max_length=20)
    branch_id: str | None = Field(default=None, min_length=1, max_length=100)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


def _view(row: APIKey) -> dict:
    expires_at = row.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return {
        "id": row.id, "name": row.name, "key_prefix": row.key_prefix,
        "role": row.role, "branch_id": row.branch_id, "expires_at": row.expires_at, "revoked_at": row.revoked_at,
        "last_used_at": row.last_used_at, "created_at": row.created_at,
        "active": row.revoked_at is None and (
            expires_at is None or expires_at > datetime.now(timezone.utc)
        ),
    }


@router.post("", status_code=201)
def create_api_key(
    payload: APIKeyCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if payload.role == "staff":
        if not payload.branch_id or not payload.expires_in_days or payload.expires_in_days > 30:
            raise HTTPException(status_code=422, detail="Staff requires a branch and 1–30 days of access")
        if not db.query(BusinessBranch.id).filter_by(
            tenant_id=principal.tenant_id, id=payload.branch_id, active=True
        ).first():
            raise HTTPException(status_code=404, detail="Active branch not found")
    elif payload.branch_id or payload.role not in ROLES:
        raise HTTPException(status_code=422, detail="Unsupported API key role")
    if principal.role == "admin" and payload.role in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Admins cannot create privileged keys")
    active_count = db.query(APIKey).filter_by(
        tenant_id=principal.tenant_id, revoked_at=None
    ).count()
    if active_count >= 50:
        raise HTTPException(status_code=409, detail="Tenant API key limit (50) reached")

    raw_key = "cfi_" + secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = APIKey(
        id=str(uuid4()),
        tenant_id=principal.tenant_id,
        name=payload.name,
        key_prefix=raw_key[:12],
        key_hash=hashlib.sha256(raw_key.encode()).hexdigest(),
        role=payload.role, branch_id=payload.branch_id,
        expires_at=now + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days else None,
    )
    db.add(row)
    record_audit_event(
        db, principal.tenant_id, "api_key.created", "api_key", row.id,
        {"name": row.name, "role": row.role, "key_prefix": row.key_prefix},
    )
    db.commit()
    db.refresh(row)
    return {
        **_view(row),
        "api_key": raw_key,
        "secret_notice": "Copy this key now. The raw API key cannot be retrieved again.",
    }


@router.get("")
def list_api_keys(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    rows = db.query(APIKey).filter_by(
        tenant_id=principal.tenant_id
    ).order_by(APIKey.created_at.desc()).all()
    return [_view(row) for row in rows]


@router.delete("/{key_id}", status_code=204)
def revoke_api_key(
    key_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    row = db.query(APIKey).filter_by(
        id=key_id, tenant_id=principal.tenant_id
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="API key not found")
    if row.id == principal.api_key_id:
        raise HTTPException(status_code=409, detail="Use a different key to revoke this credential")
    if row.role == "owner" and principal.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can revoke an owner key")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        record_audit_event(
            db, principal.tenant_id, "api_key.revoked", "api_key", row.id,
            {"name": row.name, "role": row.role, "key_prefix": row.key_prefix},
        )
        db.commit()
    return None
