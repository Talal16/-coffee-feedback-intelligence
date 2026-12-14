"""Which external AI provider this owner consented to. Owner-only to change, audited, and sends nothing by itself."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cfi.ai.provider import PROVIDERS, is_configured
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.session import get_db
from cfi.services import ai_choice
from cfi.services.ai_consent import consent_state, set_consent
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant

router = APIRouter(prefix="/ai", tags=["ai-provider"])


class ConsentUpdate(BaseModel):
    provider: str | None = None


@router.get("/provider")
def read_provider(principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    settings = get_settings()
    state = consent_state(db, principal.tenant_id)
    return {
        "consented_provider": state["provider"],
        "warning_version": state["warning_version"],
        "warning_en": state["warning_en"],
        "warning_ar": state["warning_ar"],
        "providers": [{"name": p, "configured": is_configured(p, settings)} for p in PROVIDERS],
    }


@router.put("/consent")
def update_consent(payload: ConsentUpdate,
                   principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    if payload.provider is not None and payload.provider not in PROVIDERS:
        raise HTTPException(status_code=422, detail="Unsupported provider")
    if payload.provider is not None and not is_configured(payload.provider, get_settings()):
        raise HTTPException(status_code=422, detail="Provider is not configured on this deployment")
    ensure_tenant(db, principal.tenant_id)
    state = set_consent(db, principal.tenant_id, payload.provider)
    record_audit_event(db, principal.tenant_id, "ai.consent_updated", "setting", "external_ai_consent",
                       {"provider": state["provider"]})
    db.commit()
    return {"consented_provider": state["provider"]}


class ChoiceUpdate(BaseModel):
    provider: str
    consent: bool = False
    approve_paid: bool = False


@router.get("/choice")
def read_choice(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """The provider options for setup (free baseline, free tier, paid), the owner's choice and what is missing."""
    return ai_choice.state(db, principal.tenant_id, get_settings())


@router.put("/choice")
def update_choice(payload: ChoiceUpdate, principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    """Owner only. A free provider needs consent; a paid provider also needs explicit approval of paid usage."""
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    ensure_tenant(db, principal.tenant_id)
    try:
        ai_choice.choose(db, principal.tenant_id, payload.provider, payload.consent, payload.approve_paid)
    except ai_choice.ChoiceError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    tier = ai_choice.CATALOG[payload.provider]["tier"]
    record_audit_event(db, principal.tenant_id, "ai.provider_chosen", "setting", ai_choice.CHOICE_KEY,
                       {"provider": payload.provider, "tier": tier,
                        "paid_approved": tier == "paid" and payload.approve_paid,
                        "warning_version": consent_state(db, principal.tenant_id)["warning_version"]})
    db.commit()
    return ai_choice.state(db, principal.tenant_id, get_settings())
