"""Owner integration centre: connect, choose locations, authorize collection, disconnect.

Admin or owner of the tenant only (central gate in cfi/api/dependencies.py; staff are refused;
cookie sessions need the CSRF header on every change). The tenant always comes from the
authenticated principal or from a server-signed value, never from a query parameter.
Responses never include client ids, client secrets, tokens, codes or provider responses.
"""
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import BusinessBranch
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant
from cfi.services.connector_config import (
    enable_for_tenant,
    public_view,
    ready_providers,
    set_config,
    settings_for,
    update_settings,
)
from cfi.services.connector_oauth import (
    BEGIN_TTL_SECONDS,
    ConnectorOAuthError,
    begin_authorization,
    binding_cookie_name,
    cancel_authorization,
    complete_authorization,
    disconnect,
    start_authorization,
)
from cfi.services.connector_platform import get_account
from cfi.services.connector_registry import CONNECTOR_SPECS, enabled_keys, operator_secret
from cfi.services.connector_tokens import decrypt_tokens
from cfi.services.connectors import gbp_locations
from cfi.services.oauth_flow import STATE_TTL_SECONDS

router = APIRouter(prefix="/connectors", tags=["connectors"])
GBP = "google_business_profile"


class ConnectorConfigUpdate(BaseModel):
    """Legacy self-hosting path. The owner dashboard no longer sends client ids or secrets."""
    enabled: bool
    client_id: str = Field(default="", max_length=200)
    client_secret: str | None = Field(default=None, max_length=500)
    settings: dict | None = None


class ConnectorEnable(BaseModel):
    enabled: bool


class LocationChoice(BaseModel):
    parent: str = Field(max_length=200)
    branch_id: str = Field(max_length=100)
    confirmed: bool = False


class LocationSelection(BaseModel):
    selections: list[LocationChoice] = Field(default_factory=list, max_length=200)
    collection_authorized: bool = False


def _connection(db: Session, tenant_id: str, provider: str) -> dict:
    account = get_account(db, tenant_id, provider)
    if account is None:
        return {"status": "not_connected"}
    return {
        "status": account.status,
        "last_sync_at": account.last_sync_at.isoformat() if account.last_sync_at else None,
        "last_error_code": account.last_error_code,
    }


def _owner_view(db: Session, tenant_id: str, provider: str, settings) -> dict:
    """What the owner needs to decide: the exact permission, the narrow use, what is missing.
    Technical fields (client ids, secrets, raw settings) are not part of this view."""
    spec = CONNECTOR_SPECS[provider]
    view = public_view(db, tenant_id, provider)
    stored = settings_for(db, tenant_id, provider)
    missing = []
    if provider not in enabled_keys(settings) or not getattr(settings, spec.client_id_setting, ""):
        missing.append("deployment_not_enabled")
    elif not operator_secret(settings, provider) and not view.get("secret_set"):
        missing.append("operator_credentials_missing")
    if not settings.cfi_oauth_state_secret:
        missing.append("deployment_not_enabled")
    return {
        "provider": provider,
        "enabled": view["enabled"],
        "ready_to_connect": not missing and provider in ready_providers(db, tenant_id, settings),
        "missing": sorted(set(missing)),
        "permission": {
            "scopes": list(spec.scopes),
            "operations": list(spec.operations),
            "scope_is_broader_than_use": spec.scope_is_broader_than_use,
            "read_only_use": True,
        },
        "prerequisites": list(spec.prerequisites),
        "locations_selected": len(stored.get("gbp_locations") or []),
        "collection_authorized": bool(stored.get("collection_authorized")),
        "connection": _connection(db, tenant_id, provider),
    }


@router.get("")
def list_connectors(principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    settings = get_settings()
    items = []
    for key in sorted(CONNECTOR_SPECS):
        view = public_view(db, principal.tenant_id, key)
        view["connection"] = _connection(db, principal.tenant_id, key)
        view["owner"] = _owner_view(db, principal.tenant_id, key, settings)
        items.append(view)
    return {"connectors": items}


_OAUTH_ERROR_STATUS = {
    "unknown_connector": 404,
    "connector_not_found": 404,
    "invalid_state": 400,
    "invalid_begin_link": 400,
    "no_pending_authorization": 400,
    "authorization_denied": 400,
    "authorization_expired": 400,
    "browser_mismatch": 403,
    "initiator_not_valid": 403,
    "admin_role_required": 403,
}


def _oauth_http_error(exc: ConnectorOAuthError) -> HTTPException:
    return HTTPException(status_code=_OAUTH_ERROR_STATUS.get(str(exc), 409), detail=str(exc))


def _wants_html(request: Request) -> bool:
    return "text/html" in (request.headers.get("accept") or "")


def _finish(request: Request, provider: str, status_code: int, body: dict, clear_cookie: bool = True):
    """Browser navigations go back to the dashboard with a short result code; API clients get
    JSON. The binding cookie is always cleared."""
    settings = get_settings()
    if _wants_html(request):
        result = body.get("status") if status_code == 200 else body.get("detail", "failed")
        query = urlencode({"connector": provider, "connector_result": str(result)[:60]})
        response = RedirectResponse(f"{settings.cfi_dashboard_base_url.rstrip('/')}/?{query}",
                                    status_code=303)
    else:
        response = JSONResponse(body, status_code=status_code)
    if clear_cookie:
        response.delete_cookie(binding_cookie_name(provider), path=f"/api/v1/connectors/{provider}/")
    return response


@router.put("/{provider}/enabled")
def set_connector_enabled(provider: str, payload: ConnectorEnable,
                          principal: TenantPrincipal = Depends(get_tenant_principal),
                          db: Session = Depends(get_db)):
    """Owner switch: no client id, no secret, no technical settings."""
    if provider not in CONNECTOR_SPECS:
        raise HTTPException(status_code=404, detail="Unknown connector")
    ensure_tenant(db, principal.tenant_id)
    enable_for_tenant(db, tenant_id=principal.tenant_id, provider=provider, enabled=payload.enabled)
    record_audit_event(db, principal.tenant_id, "connector.enabled_changed", "connector_config",
                       provider, {"enabled": payload.enabled})
    db.commit()
    return _owner_view(db, principal.tenant_id, provider, get_settings())


@router.post("/{provider}/authorize")
def start_connector_authorization(provider: str,
                                  principal: TenantPrincipal = Depends(get_tenant_principal),
                                  db: Session = Depends(get_db)):
    """Admin or owner. Returns a one-time link on this API that leads to the provider's consent."""
    ensure_tenant(db, principal.tenant_id)
    try:
        url = start_authorization(db, tenant_id=principal.tenant_id, provider=provider,
                                  settings=get_settings(), principal=principal)
    except ConnectorOAuthError as exc:
        raise _oauth_http_error(exc) from exc
    record_audit_event(db, principal.tenant_id, "connector.authorization_started", "connector_account",
                       provider, {})
    db.commit()
    return {"authorization_url": url, "expires_in": BEGIN_TTL_SECONDS}


@router.get("/{provider}/begin")
def begin_connector_authorization(provider: str, request: Request, txn: str | None = None,
                                  db: Session = Depends(get_db)):
    """Opened by the owner's browser. Binds the browser with an HttpOnly cookie and forwards to
    the provider. The link is signed, single-use and expires in two minutes."""
    settings = get_settings()
    if not txn or len(txn) > 2048:
        return _finish(request, provider, 400, {"detail": "invalid_begin_link"}, clear_cookie=False)
    try:
        provider_url, binding = begin_authorization(db, provider=provider, txn=txn, settings=settings)
    except ConnectorOAuthError as exc:
        err = _oauth_http_error(exc)
        # A failed begin link must not clear a binding another tab legitimately holds.
        return _finish(request, provider, err.status_code, {"detail": err.detail}, clear_cookie=False)
    response = RedirectResponse(provider_url, status_code=302)
    response.set_cookie(
        binding_cookie_name(provider), binding, max_age=STATE_TTL_SECONDS, httponly=True,
        secure=settings.cfi_public_base_url.startswith("https://"), samesite="lax",
        path=f"/api/v1/connectors/{provider}/",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/{provider}/callback")
def connector_authorization_callback(provider: str, request: Request, code: str | None = None,
                                     state: str | None = None, error: str | None = None,
                                     db: Session = Depends(get_db)):
    """Reached by the owner's browser after the provider's consent. Authenticated by the signed
    state, the server-side transaction (nonce, initiator, expiry) and the browser binding cookie.
    The query string (code, state) is never logged or stored."""
    settings = get_settings()
    if error:
        cancel_authorization(db, provider=provider, state=state, settings=settings)
        return _finish(request, provider, 400, {"detail": "authorization_denied"})
    if not code or not state or len(code) > 2048 or len(state) > 2048:
        return _finish(request, provider, 400, {"detail": "invalid_callback"})
    try:
        result = complete_authorization(
            db, provider=provider, code=code, state=state, settings=settings,
            browser_binding=request.cookies.get(binding_cookie_name(provider)),
        )
    except ConnectorOAuthError as exc:
        err = _oauth_http_error(exc)
        return _finish(request, provider, err.status_code, {"detail": err.detail})
    return _finish(request, provider, 200, result)


@router.post("/{provider}/disconnect")
def disconnect_connector(provider: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                         db: Session = Depends(get_db)):
    """Revoke at the provider where supported and erase credentials, pending state, location
    choices and collection consent."""
    try:
        return disconnect(db, tenant_id=principal.tenant_id, provider=provider)
    except ConnectorOAuthError as exc:
        raise _oauth_http_error(exc) from exc


def _gbp_token(db: Session, tenant_id: str) -> str:
    account = get_account(db, tenant_id, GBP)
    if account is None or account.status not in ("connected", "failed"):
        raise HTTPException(status_code=409, detail="connector_not_connected")
    token = decrypt_tokens(account.encrypted_tokens).get("access_token")
    if not token:
        raise HTTPException(status_code=409, detail="connector_token_missing")
    return token


def _discover(token: str) -> dict:
    try:
        return gbp_locations.discover(token)
    except gbp_locations.GBPDiscoveryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(f"/{GBP}/locations")
def list_gbp_locations(principal: TenantPrincipal = Depends(get_tenant_principal),
                       db: Session = Depends(get_db)):
    """Every location the grant can reach, eligible ones and exclusions with reasons, plus this
    tenant's branches and the owner's saved choices. Nothing is collected here."""
    found = _discover(_gbp_token(db, principal.tenant_id))
    branches = (db.query(BusinessBranch)
                .filter_by(tenant_id=principal.tenant_id, active=True)
                .order_by(BusinessBranch.name).all())
    stored = settings_for(db, principal.tenant_id, GBP)
    return {
        **found,
        "branches": [{"id": b.id, "name": b.name} for b in branches],
        "selections": stored.get("gbp_locations") or [],
        "collection_authorized": bool(stored.get("collection_authorized")),
    }


@router.put(f"/{GBP}/locations")
def save_gbp_locations(payload: LocationSelection,
                       principal: TenantPrincipal = Depends(get_tenant_principal),
                       db: Session = Depends(get_db)):
    """Save owner-confirmed location→branch pairs and, separately, consent to collect reviews.
    Locations are re-checked against Google now; a choice outside the grant is refused."""
    found = _discover(_gbp_token(db, principal.tenant_id))
    branch_ids = {row.id for row in db.query(BusinessBranch.id).filter_by(
        tenant_id=principal.tenant_id, active=True)}
    try:
        chosen = gbp_locations.validate_selection(
            [item.model_dump() for item in payload.selections], found, branch_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    authorized = payload.collection_authorized and bool(chosen)
    changes = {"gbp_locations": chosen, "collection_authorized": authorized,
               "collection_authorized_at": datetime.now(timezone.utc).isoformat() if authorized else None}
    try:
        update_settings(db, tenant_id=principal.tenant_id, provider=GBP, changes=changes)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    record_audit_event(db, principal.tenant_id, "connector.locations_saved", "connector_config", GBP,
                       {"locations": len(chosen), "excluded_by_google": len(found["excluded"]),
                        "collection_authorized": authorized, "partial_listing": found["partial"]})
    db.commit()
    return {"selections": chosen, "collection_authorized": authorized,
            "excluded": found["excluded"], "partial": found["partial"]}


@router.put("/{provider}/config")
def update_connector_config(provider: str, payload: ConnectorConfigUpdate,
                            principal: TenantPrincipal = Depends(get_tenant_principal),
                            db: Session = Depends(get_db)):
    """Legacy single-owner self-hosting. Refused when the operator holds the secret, so a hosted
    owner is never asked for one."""
    if provider not in CONNECTOR_SPECS:
        raise HTTPException(status_code=404, detail="Unknown connector")
    if payload.client_secret is not None and operator_secret(get_settings(), provider):
        raise HTTPException(status_code=422, detail="secret_is_operator_managed")
    ensure_tenant(db, principal.tenant_id)
    try:
        set_config(db, tenant_id=principal.tenant_id, provider=provider, enabled=payload.enabled,
                   client_id=payload.client_id, client_secret=payload.client_secret,
                   settings=payload.settings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # Audit records what changed, never the secret or the client id value.
    record_audit_event(db, principal.tenant_id, "connector.config_updated", "connector_config", provider,
                       {"enabled": payload.enabled, "secret_changed": payload.client_secret is not None})
    db.commit()
    return public_view(db, principal.tenant_id, provider)
