"""Competitors: Rafiq suggests, the owner decides, and public opinion is kept apart from the owner's feedback."""
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.api.dependencies import ROLE_RANK, TenantPrincipal, get_tenant_principal
from cfi.db.models import Competitor, CompetitorItem, CompetitorSource
from cfi.db.session import get_db
from cfi.services import competitor_actions as actions
from cfi.services import competitor_analysis as analysis
from cfi.services import competitor_collection as collection
from cfi.services import competitors as service
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant

router = APIRouter(prefix="/competitors", tags=["competitors"])


class CompetitorIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    area: str = Field(default="", max_length=160)
    business_type: str = Field(default="", max_length=80)
    price_level: Literal["budget", "mid", "premium", "unknown"] = "unknown"
    links: list[str] = Field(default_factory=list, max_length=10)
    reason: str = Field(default="", max_length=600)
    evidence_links: list[str] = Field(default_factory=list, max_length=10)


class SuggestionsIn(BaseModel):
    competitors: list[CompetitorIn] = Field(min_length=1, max_length=service.MAX_PER_RESEARCH)


class DecisionIn(BaseModel):
    confirm: bool


class SourceIn(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    terms_permit: bool = False


class NotesIn(BaseModel):
    notes: list[str] = Field(min_length=1, max_length=200)
    kind: Literal["opinion", "feature"] = "opinion"
    rating: int | None = Field(default=None, ge=1, le=5)
    source: str = Field(default="owner_note", max_length=80)
    url: str | None = Field(default=None, max_length=500)


def _out(row: Competitor, items: int = 0, sources: list[CompetitorSource] = ()) -> dict:
    return {"id": row.id, "name": row.name, "area": row.area, "business_type": row.business_type,
            "price_level": row.price_level, "links": row.links, "reason": row.reason,
            "evidence_links": row.evidence_links, "status": row.status, "origin": row.origin,
            "decided_at": row.decided_at, "items": items,
            "sources": [{"id": s.id, "url": s.url, "host": s.host, "last_run_at": s.last_run_at,
                         "last_result": s.last_result} for s in sources]}


def _find(db: Session, principal: TenantPrincipal, competitor_id: str) -> Competitor:
    row = service.get(db, principal.tenant_id, competitor_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Competitor not found")
    return row


def _admin(principal: TenantPrincipal) -> None:
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")


def _actor(principal: TenantPrincipal) -> str:
    return (principal.api_key_id or principal.auth_session_id or principal.role)[:80]


def _run(db: Session, call):
    """Service errors to HTTP. Anything half-written is rolled back."""
    try:
        return call()
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except service.CompetitorError as exc:
        db.rollback()
        code = str(exc)
        raise HTTPException(status_code=409 if code == "competitor_not_confirmed" else 422, detail=code) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="already_exists_retry") from exc


@router.get("/research-brief")
def research_brief(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return service.research_brief(db, principal.tenant_id)


@router.get("")
def list_competitors(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    tenant = principal.tenant_id
    rows = db.query(Competitor).filter_by(tenant_id=tenant).order_by(Competitor.created_at, Competitor.name).all()
    sources = db.query(CompetitorSource).filter_by(tenant_id=tenant).all()
    out = []
    for row in rows:
        items = db.query(CompetitorItem).filter_by(tenant_id=tenant, competitor_id=row.id).count()
        out.append(_out(row, items, [s for s in sources if s.competitor_id == row.id]))
    return out


@router.get("/comparison")
def comparison(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """Where the owner is better, where a competitor is better, and gaps. Public opinion, not verified fact."""
    return analysis.compare(db, principal.tenant_id)


@router.get("/actions")
def suggested_actions(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return actions.suggest_actions(db, principal.tenant_id)


class ProposeIn(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=actions.MAX_ACTIONS)


@router.post("/actions", status_code=201)
def propose_actions(payload: ProposeIn, principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    """Send suggestions to the existing approval gate. They stay proposed until the owner approves them."""
    issues = _run(db, lambda: actions.propose(db, principal.tenant_id, payload.keys))
    for issue in issues:
        record_audit_event(db, principal.tenant_id, "issue.created", "issue", issue.id,
                           {"priority": issue.priority, "origin": issue.origin})
    db.commit()
    return [{"id": i.id, "title": i.title, "approval_status": i.approval_status} for i in issues]


@router.post("/suggestions", status_code=201)
def suggest(payload: SuggestionsIn, principal: TenantPrincipal = Depends(get_tenant_principal),
            db: Session = Depends(get_db)):
    """Rafiq's research. Stored as suggestions only: the owner still has to confirm each one."""
    ensure_tenant(db, principal.tenant_id)
    result = _run(db, lambda: service.suggest(db, principal.tenant_id,
                                              [c.model_dump() for c in payload.competitors]))
    record_audit_event(db, principal.tenant_id, "competitor.suggested", "competitor", principal.tenant_id,
                       {"count": len(result["stored"])})
    db.commit()
    return {**result, "stored": [_out(r) for r in result["stored"]]}


@router.post("", status_code=201)
def add_competitor(payload: CompetitorIn, principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    row = _run(db, lambda: service.add_by_owner(db, principal.tenant_id, principal.role, _actor(principal),
                                                payload.model_dump()))
    record_audit_event(db, principal.tenant_id, "competitor.added", "competitor", row.id)
    db.commit()
    return _out(row)


@router.post("/{competitor_id}/decision")
def decide(competitor_id: str, payload: DecisionIn, principal: TenantPrincipal = Depends(get_tenant_principal),
           db: Session = Depends(get_db)):
    """Confirm, or reject (remove). Rejecting also deletes everything collected about that competitor."""
    row = _find(db, principal, competitor_id)
    _run(db, lambda: service.decide(db, row, principal.role, _actor(principal), payload.confirm))
    record_audit_event(db, principal.tenant_id, "competitor.decided", "competitor", row.id, {"status": row.status})
    db.commit()
    return _out(row)


@router.get("/{competitor_id}/items")
def list_items(competitor_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    """The evidence: public text, its source, link and dates. Untrusted data, shown as plain text."""
    row = _find(db, principal, competitor_id)
    items = (db.query(CompetitorItem).filter_by(tenant_id=principal.tenant_id, competitor_id=row.id)
             .order_by(CompetitorItem.collected_at.desc(), CompetitorItem.id).limit(200).all())
    return [{"id": i.id, "kind": i.kind, "source": i.source, "url": i.source_url, "rating": i.rating, "text": i.text,
             "occurred_at": i.occurred_at, "collected_at": i.collected_at} for i in items]


@router.post("/{competitor_id}/sources", status_code=201)
def approve_source(competitor_id: str, payload: SourceIn, principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    row = _find(db, principal, competitor_id)
    source = _run(db, lambda: collection.approve_source(db, row, principal.role, _actor(principal), payload.url,
                                                        payload.terms_permit))
    record_audit_event(db, principal.tenant_id, "competitor.source_approved", "competitor", row.id,
                       {"host": source.host})
    db.commit()
    return {"id": source.id, "url": source.url, "host": source.host}


@router.post("/{competitor_id}/sources/{source_id}/collect")
def collect(competitor_id: str, source_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
            db: Session = Depends(get_db)):
    """Read one approved page now. One page per call, at least 10 seconds between pages of one host."""
    _admin(principal)
    row = _find(db, principal, competitor_id)
    source = db.query(CompetitorSource).filter_by(id=source_id, tenant_id=principal.tenant_id,
                                                  competitor_id=row.id).one_or_none()
    if source is None:
        raise HTTPException(status_code=404, detail="Page not found")
    try:
        result = collection.collect_source(db, row, source)
    except service.CompetitorError as exc:
        db.rollback()
        code = str(exc)
        raise HTTPException(status_code=429 if code == "rate_limited_wait" else 409, detail=code) from exc
    record_audit_event(db, principal.tenant_id, "competitor.collected", "competitor", row.id,
                       {"result": result["result"], "stored": result["stored"]})
    db.commit()
    return result


@router.post("/{competitor_id}/notes", status_code=201)
def paste_notes(competitor_id: str, payload: NotesIn, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    _admin(principal)
    row = _find(db, principal, competitor_id)
    rows = [{"text": n, "kind": payload.kind, "rating": payload.rating, "source": payload.source,
             "url": payload.url} for n in payload.notes if n.strip()]
    result = _run(db, lambda: collection.ingest(db, row, rows, "owner_note"))
    record_audit_event(db, principal.tenant_id, "competitor.notes_added", "competitor", row.id,
                       {"stored": result["stored"]})
    db.commit()
    return result


@router.post("/import", status_code=201)
async def import_file(file: UploadFile = File(...), permissions_verified: bool = False,
                      principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    """CSV/XLSX with `competitor` and `text`, optionally rating, kind, source, url, occurred_at. Others are ignored."""
    _admin(principal)
    if not permissions_verified:
        raise HTTPException(status_code=403, detail="Confirm you are allowed to use this file")
    raw = await file.read(collection.MAX_FILE_BYTES + 1)
    await file.close()

    def load():
        return collection.ingest_by_name(db, principal.tenant_id, collection.parse_table(file.filename or "", raw))

    result = _run(db, load)
    record_audit_event(db, principal.tenant_id, "competitor.imported", "competitor", principal.tenant_id,
                       {"stored": sum(c["stored"] for c in result["competitors"].values())})
    db.commit()
    return result
