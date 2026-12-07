"""Owner integration centre: list connectors and set this tenant's connector settings.

Admin only (see cfi/api/dependencies.py). Responses never include client secrets or tokens.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant
from cfi.services.connector_config import public_view, set_config
from cfi.services.connector_platform import get_account
from cfi.services.connector_registry import CONNECTOR_SPECS

router = APIRouter(prefix="/connectors", tags=["connectors"])


class ConnectorConfigUpdate(BaseModel):
    enabled: bool
    client_id: str = Field(default="", max_length=200)
    client_secret: str | None = Field(default=None, max_length=500)
    settings: dict | None = None


def _connection(db: Session, tenant_id: str, provider: str) -> dict:
    account = get_account(db, tenant_id, provider)
    if account is None:
        return {"status": "not_connected"}
    return {
        "status": account.status,
        "last_sync_at": account.last_sync_at.isoformat() if account.last_sync_at else None,
        "last_error_code": account.last_error_code,
    }


@router.get("")
def list_connectors(principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    items = []
    for key in sorted(CONNECTOR_SPECS):
        view = public_view(db, principal.tenant_id, key)
        view["connection"] = _connection(db, principal.tenant_id, key)
        items.append(view)
    return {"connectors": items}


@router.put("/{provider}/config")
def update_connector_config(provider: str, payload: ConnectorConfigUpdate,
                            principal: TenantPrincipal = Depends(get_tenant_principal),
                            db: Session = Depends(get_db)):
    if provider not in CONNECTOR_SPECS:
        raise HTTPException(status_code=404, detail="Unknown connector")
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
