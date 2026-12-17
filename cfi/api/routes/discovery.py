"""The owner can review a discovery handoff saved by an authorized agent."""
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import DiscoveryBrief
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant

router = APIRouter(prefix="/settings/discovery", tags=["discovery"])


class ResearchSource(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=140)
    scope: str = Field(min_length=1, max_length=400)
    status: Literal["confirmed", "awaiting_permission", "unavailable"]
    checked_on: date | None = None
    reference: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_confirmation(self):
        if self.status == "confirmed" and (self.checked_on is None or not self.reference):
            raise ValueError("Confirmed coverage requires a check date and an evidence reference")
        return self


class ResearchHandoff(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    business_name: str = Field(min_length=1, max_length=140)
    quality_goal: str = Field(min_length=1, max_length=400)
    business_sources: list[ResearchSource] = Field(max_length=25)
    competitor_sources: list[ResearchSource] = Field(max_length=25)
    findings: list[str] = Field(default_factory=list, max_length=8)
    next_step: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def validate_findings(self):
        if any(not item.strip() or len(item) > 500 for item in self.findings):
            raise ValueError("Findings must be between 1 and 500 characters")
        return self


@router.get("")
def read_discovery(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    row = db.get(DiscoveryBrief, principal.tenant_id)
    return {"report": row.report, "updated_at": row.updated_at} if row else {"report": None, "updated_at": None}


@router.put("")
def save_discovery(
    payload: ResearchHandoff,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    ensure_tenant(db, principal.tenant_id)
    row = db.get(DiscoveryBrief, principal.tenant_id)
    report = payload.model_dump(mode="json")
    if row is None:
        try:
            with db.begin_nested():
                row = DiscoveryBrief(tenant_id=principal.tenant_id, report=report)
                db.add(row)
                db.flush()
        except IntegrityError:
            row = db.get(DiscoveryBrief, principal.tenant_id)
            if row is None:
                raise
    row.report = report
    row.updated_at = datetime.now(timezone.utc)
    record_audit_event(db, principal.tenant_id, "discovery.saved", "discovery", principal.tenant_id, {
        "business_sources": len(payload.business_sources),
        "competitor_sources": len(payload.competitor_sources),
    })
    db.commit()
    return {"report": row.report, "updated_at": row.updated_at}
