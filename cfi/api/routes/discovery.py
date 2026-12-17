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
from cfi.services.discovery_research import run_research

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


def _read(row: DiscoveryBrief | None) -> dict:
    if row is None:
        return {"report": None, "latest_run": None, "updated_at": None}
    report = {key: value for key, value in row.report.items() if key != "latest_run"}
    return {"report": report or None, "latest_run": row.report.get("latest_run"), "updated_at": row.updated_at}


def _store(db: Session, tenant_id: str, *, report: dict | None = None,
           latest_run: dict | None = None) -> DiscoveryBrief:
    ensure_tenant(db, tenant_id)
    query = db.query(DiscoveryBrief).filter_by(tenant_id=tenant_id).populate_existing().with_for_update()
    row = query.one_or_none()
    if row is None:
        try:
            with db.begin_nested():
                row = DiscoveryBrief(tenant_id=tenant_id, report={})
                db.add(row)
                db.flush()
        except IntegrityError:
            row = query.one_or_none()
            if row is None:
                raise
    combined = {**row.report}
    if report is not None:
        combined = {**report, **({"latest_run": combined["latest_run"]} if "latest_run" in combined else {})}
    if latest_run is not None:
        combined["latest_run"] = latest_run
    row.report = combined
    row.updated_at = datetime.now(timezone.utc)
    return row


@router.get("")
def read_discovery(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    return _read(db.get(DiscoveryBrief, principal.tenant_id))


@router.put("")
def save_discovery(
    payload: ResearchHandoff,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    row = _store(db, principal.tenant_id, report=payload.model_dump(mode="json"))
    record_audit_event(db, principal.tenant_id, "discovery.saved", "discovery", principal.tenant_id, {
        "business_sources": len(payload.business_sources),
        "competitor_sources": len(payload.competitor_sources),
    })
    db.commit()
    return _read(row)


@router.post("/run")
def refresh_research(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    result = run_research(db, principal.tenant_id)
    row = _store(db, principal.tenant_id, latest_run=result)
    record_audit_event(db, principal.tenant_id, "discovery.research_run", "discovery", principal.tenant_id, {
        "business_sources": len(result["business_collection"]),
        "competitor_sources": len(result["competitor_collection"]),
        "problems": len(result["problems"]),
    })
    db.commit()
    return _read(row)
