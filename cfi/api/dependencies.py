import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import APIKey, BusinessBranch
from cfi.db.session import get_db
from cfi.services.rate_limit import enforce_public_rate_limit

bearer = HTTPBearer(auto_error=False)
ROLE_RANK = {"viewer": 0, "analyst": 1, "admin": 2, "owner": 3}


@dataclass(frozen=True)
class TenantPrincipal:
    tenant_id: str
    role: str = "owner"
    api_key_id: str | None = None
    auth_session_id: str | None = None
    branch_id: str | None = None


def _authorize_request(principal: TenantPrincipal, request: Request | None) -> None:
    if principal.role == "staff":
        if request is not None and principal.branch_id:
            path = request.scope["path"]
            if request.method == "GET" and path in {
                "/api/v1/catalog/branches", "/api/v1/action-tasks"
            }:
                return
            task_id = request.path_params.get("task_id")
            if request.method == "POST" and task_id and path == f"/api/v1/action-tasks/{task_id}/done":
                return
        raise HTTPException(status_code=403, detail="Staff task access only")
    if request is None:
        return
    method = request.method.upper()
    path = request.url.path
    role_rank = ROLE_RANK.get(principal.role, -1)

    if method in {"GET", "HEAD", "OPTIONS"}:
        if (
            path == "/api/v1/privacy/export"
            or path.startswith("/api/v1/api-keys")
            or path.startswith("/api/v1/governance/ai")
            or path.startswith("/api/v1/webhooks/endpoints")
            or path.startswith("/api/v1/connectors")
            or path.startswith("/api/v1/settings")
            or path.startswith("/api/v1/monitoring")
            or path.startswith("/api/v1/customer-care")
        ) and role_rank < ROLE_RANK["admin"]:
            raise HTTPException(status_code=403, detail="Admin role required")
        return

    if role_rank < ROLE_RANK["analyst"]:
        raise HTTPException(status_code=403, detail="Analyst role or higher required")

    admin_only = (
        path.startswith("/api/v1/api-keys")
        or path.startswith("/api/v1/governance/ai")
        or path.startswith("/api/v1/webhooks/endpoints")
        or path.startswith("/api/v1/webhooks/deliveries")
        or path.startswith("/api/v1/connectors")
        or path.startswith("/api/v1/settings")
        or path.startswith("/api/v1/branding")
        or path.startswith("/api/v1/customer-care")
        or (path.startswith("/api/v1/catalog") and method in {"POST", "PATCH", "PUT", "DELETE"})
    )
    if admin_only and role_rank < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")

    if path == "/api/v1/privacy/data" and role_rank < ROLE_RANK["owner"]:
        raise HTTPException(status_code=403, detail="Owner role required")


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _principal_from_session_cookie(request: Request, db: Session, cookie: str, settings) -> TenantPrincipal:
    from cfi.services import google_auth  # local import: keeps dependency graph one-way

    row = google_auth.load_session(db, cookie)
    if row is None:
        raise HTTPException(status_code=401, detail="Sign-in session expired or revoked")
    if request.method.upper() not in SAFE_METHODS:
        header = request.headers.get("x-csrf-token")
        if not google_auth.csrf_matches(cookie, header):
            raise HTTPException(status_code=403, detail="CSRF check failed")
    principal = TenantPrincipal(tenant_id=row.tenant_id, role=row.role, auth_session_id=row.id)
    _authorize_request(principal, request)
    enforce_public_rate_limit(
        db, row.tenant_id, "authenticated-api", settings.cfi_api_rate_limit_per_minute
    )
    return principal


def get_tenant_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> TenantPrincipal:
    settings = get_settings()
    if credentials is None:
        cookie = request.cookies.get("cfi_session") if request is not None else None
        if cookie and isinstance(db, Session):
            return _principal_from_session_cookie(request, db, cookie, settings)
        raise HTTPException(status_code=401, detail="Bearer API key required")
    token = credentials.credentials

    # Static deployment keys remain supported for bootstrap and emergency access.
    # They are treated as owner keys and should be rotated into managed keys.
    entries = [x.strip() for x in settings.cfi_tenant_api_keys.split(",") if "=" in x]
    for entry in entries:
        tenant_id, secret = entry.split("=", 1)
        if hmac.compare_digest(token, secret):
            principal = TenantPrincipal(tenant_id=tenant_id, role="owner")
            if isinstance(db, Session):
                _authorize_request(principal, request)
                enforce_public_rate_limit(
                    db, tenant_id, "authenticated-api", settings.cfi_api_rate_limit_per_minute
                )
            return principal

    if isinstance(db, Session):
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        key = db.query(APIKey).filter_by(key_hash=token_hash).first()
        if key is not None:
            now = datetime.now(timezone.utc)
            expires_at = key.expires_at
            if expires_at is not None and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if key.revoked_at is not None or (expires_at is not None and expires_at <= now):
                raise HTTPException(status_code=401, detail="API key is revoked or expired")
            if key.role == "staff":
                if not key.branch_id or not expires_at or not db.query(BusinessBranch.id).filter_by(
                    tenant_id=key.tenant_id, id=key.branch_id, active=True
                ).first():
                    raise HTTPException(status_code=401, detail="Inactive staff access")
            principal = TenantPrincipal(
                tenant_id=key.tenant_id, role=key.role, api_key_id=key.id, branch_id=key.branch_id
            )
            _authorize_request(principal, request)
            key.last_used_at = now
            enforce_public_rate_limit(
                db, key.tenant_id, "authenticated-api", settings.cfi_api_rate_limit_per_minute
            )
            return principal

    if settings.app_env == "development" and hmac.compare_digest(token, "dev-tenant-key"):
        principal = TenantPrincipal(tenant_id="local-dev", role="owner")
        if isinstance(db, Session):
            _authorize_request(principal, request)
            enforce_public_rate_limit(
                db, "local-dev", "authenticated-api", settings.cfi_api_rate_limit_per_minute
            )
        return principal
    raise HTTPException(status_code=401, detail="Invalid API key")
