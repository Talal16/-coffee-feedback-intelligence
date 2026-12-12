"""Growth endpoints: milestone prompts, monthly summary, and the local registry opt-in choice.

Everything here is tenant-scoped. The registry opt-in only stores the owner's choice; it sends nothing.
"""
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant
from cfi.services.growth import (
    get_registry_opt_in, monthly_summary, pending_milestones, set_registry_opt_in,
)

router = APIRouter(prefix="/growth", tags=["growth"])


class RegistryOptIn(BaseModel):
    opted_in: bool


@router.get("/milestones")
def get_milestones(principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    """Returns milestones reached since the last call. Each one is reported once."""
    return pending_milestones(db, principal.tenant_id)


@router.get("/monthly-summary")
def get_monthly_summary(principal: TenantPrincipal = Depends(get_tenant_principal),
                        db: Session = Depends(get_db)):
    return monthly_summary(db, principal.tenant_id)


@router.get("/registry")
def read_registry(principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    return {"opted_in": get_registry_opt_in(db, principal.tenant_id), "sends_data": False}


@router.put("/registry")
def update_registry(payload: RegistryOptIn,
                    principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    ensure_tenant(db, principal.tenant_id)
    value = set_registry_opt_in(db, principal.tenant_id, payload.opted_in)
    record_audit_event(db, principal.tenant_id, "growth.registry_opt_in_updated", "setting",
                       "registry_opt_in", {"opted_in": value})
    db.commit()
    return {"opted_in": value, "sends_data": False}


@router.get("/win-cards")
def list_cards(principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    from cfi.services.growth import list_win_cards
    return {"items": list_win_cards(db, principal.tenant_id)}


@router.get("/win-cards/{issue_id}")
def get_card(issue_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
             db: Session = Depends(get_db)):
    from cfi.services.growth import win_card
    card = win_card(db, principal.tenant_id, issue_id)
    if card is None:
        raise HTTPException(status_code=404, detail="No verified win for this issue")
    return card
