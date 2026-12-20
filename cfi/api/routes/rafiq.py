"""Rafiq's roles over HTTP: the setup hand-off, the per-tenant MCP token, and the read-only MCP endpoint."""
import hashlib
import json
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from cfi.api.dependencies import ROLE_RANK, TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import APIKey
from cfi.db.session import get_db
from cfi.services import growth_intelligence, mcp_server, rafiq
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant
from cfi.services.rate_limit import enforce_public_rate_limit

router = APIRouter(tags=["rafiq"])
MCP_KEY_NAME = "Rafiq MCP"
MAX_BODY_BYTES = 64 * 1024


def _active_mcp_keys(db: Session, tenant_id: str):
    return db.query(APIKey).filter(APIKey.tenant_id == tenant_id, APIKey.revoked_at.is_(None),
                                   APIKey.key_prefix.like(f"{mcp_server.TOKEN_PREFIX}%")).all()


@router.get("/rafiq/handoff")
def handoff(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """The end of setup: dashboard, staff PWA, customer QR, MCP link and WhatsApp number in one answer."""
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")
    return rafiq.handoff(db, principal.tenant_id, bool(_active_mcp_keys(db, principal.tenant_id)))


@router.post("/rafiq/mcp-token", status_code=201)
def rotate_mcp_token(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """Owner only. Revokes any earlier MCP token and returns a new one once. Read-only (viewer) by design."""
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    ensure_tenant(db, principal.tenant_id)
    now = datetime.now(timezone.utc)
    for key in _active_mcp_keys(db, principal.tenant_id):
        key.revoked_at = now
    raw = mcp_server.TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = APIKey(id=str(uuid4()), tenant_id=principal.tenant_id, name=MCP_KEY_NAME, key_prefix=raw[:12],
                 key_hash=hashlib.sha256(raw.encode()).hexdigest(), role="viewer")
    db.add(row)
    record_audit_event(db, principal.tenant_id, "rafiq.mcp_token_rotated", "api_key", row.id,
                       {"key_prefix": row.key_prefix})
    db.commit()
    return {"mcp_url": rafiq.mcp_url(), "token": raw, "key_id": row.id,
            "note": "Shown once. Add it to your AI client as a Bearer token. Read-only."}


@router.delete("/rafiq/mcp-token")
def revoke_mcp_token(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    keys = _active_mcp_keys(db, principal.tenant_id)
    for key in keys:
        key.revoked_at = datetime.now(timezone.utc)
    record_audit_event(db, principal.tenant_id, "rafiq.mcp_token_revoked", "api_key", principal.tenant_id,
                       {"revoked": len(keys)})
    db.commit()
    return {"revoked": len(keys)}


def _unauthorized() -> JSONResponse:
    return JSONResponse({"error": "MCP token required"}, status_code=401,
                        headers={"WWW-Authenticate": 'Bearer realm="cfi-rafiq-mcp"'})


def _mcp_tenant(request: Request, db: Session) -> str | None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    token = header[7:].strip()
    if not token.startswith(mcp_server.TOKEN_PREFIX) or len(token) > 200:
        return None  # dashboard and staff keys are not accepted here, only the dedicated MCP token
    key = db.query(APIKey).filter_by(key_hash=hashlib.sha256(token.encode()).hexdigest()).first()
    if key is None or key.revoked_at is not None or key.role != "viewer":
        return None
    expires = key.expires_at
    if expires is not None and (expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)) <= datetime.now(timezone.utc):
        return None
    key.last_used_at = datetime.now(timezone.utc)
    return key.tenant_id


def _origin_allowed(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True  # MCP clients outside a browser send no Origin
    allowed = {o.strip() for o in get_settings().cfi_cors_origins.split(",") if o.strip()}
    return origin in allowed


@router.post("/mcp")
async def mcp_endpoint(request: Request, db: Session = Depends(get_db)):
    """MCP Streamable HTTP endpoint (JSON responses only, no server-initiated stream)."""
    if not _origin_allowed(request):
        return JSONResponse({"error": "Origin not allowed"}, status_code=403)
    tenant_id = _mcp_tenant(request, db)
    if tenant_id is None:
        return _unauthorized()
    enforce_public_rate_limit(db, tenant_id, "mcp", get_settings().cfi_api_rate_limit_per_minute)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Too large"}},
                            status_code=413)
    try:
        message = json.loads(raw)
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
                            status_code=400)
    if isinstance(message, list):  # JSON-RPC batches were removed from MCP in 2025-06-18
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Batches not supported"}},
                            status_code=400)
    response = mcp_server.handle(db, tenant_id, message)
    db.commit()
    if response is None:
        return Response(status_code=202)
    return JSONResponse(response)


@router.post("/mcp/public")
async def mcp_public_endpoint(request: Request, db: Session = Depends(get_db)):
    """Public, data-free MCP endpoint for hosts that cannot send a tenant token (ChatGPT, Claude connectors).

    It only renders Rafiq cards from what the caller passes in; it reads no tenant data and stores nothing except a
    per-minute rate-limit bucket keyed by an HMAC of the client address. Off unless CFI_PUBLIC_MCP_ENABLED=true.
    """
    if not get_settings().cfi_public_mcp_enabled:
        return JSONResponse({"error": "Not enabled"}, status_code=404)
    if not _origin_allowed(request):
        return JSONResponse({"error": "Origin not allowed"}, status_code=403)
    try:
        growth_intelligence.consume_rate_limit(db, request.client.host if request.client else "unknown",
                                               scope="public-mcp", limit=60)
    except growth_intelligence.RateLimited:
        db.commit()
        return JSONResponse({"error": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
    db.commit()
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Too large"}},
                            status_code=413)
    try:
        message = json.loads(raw)
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
                            status_code=400)
    if isinstance(message, list):
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Batches not supported"}},
                            status_code=400)
    response = mcp_server.handle_public(message)
    return Response(status_code=202) if response is None else JSONResponse(response)


@router.get("/mcp")
def mcp_no_stream():
    return Response(status_code=405, headers={"Allow": "POST"})
