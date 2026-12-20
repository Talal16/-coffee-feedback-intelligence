"""Rafiq Growth Intelligence over HTTP.

Public:
  POST /growth-intelligence/events   aggregate-only events from Rafiq-owned pages (off until enabled)
  GET  /growth-intelligence/schema   the event schema, allowed values and privacy classes (transparency)
  GET  /growth-intelligence/client.js  the small page snippet
Founder only (Authorization: Bearer <founder token>; every call is written to growth_access_log):
  GET  /growth-intelligence/founder            the dashboard page (data loads only with the token)
  GET  /growth-intelligence/founder/summary    sections, metrics with definitions, coverage, unavailable metrics
  GET  /growth-intelligence/founder/insights   deterministic improvement insights
  GET  /growth-intelligence/founder/claims     marketing statements that real data supports
  POST /growth-intelligence/founder/purge      enforce retention now
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.session import get_db
from cfi.services import growth_intelligence as gi
from cfi.services import growth_schema as schema

router = APIRouter(prefix="/growth-intelligence", tags=["growth-intelligence"])
STATIC = Path(__file__).resolve().parents[2] / "assets" / "growth"
MAX_EVENTS = 20
MAX_RANGE_DAYS = 400


class EventBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[dict] = Field(min_length=1, max_length=MAX_EVENTS)


@router.post("/events", status_code=202)
def collect(batch: EventBatch, request: Request, db: Session = Depends(get_db)):
    if not gi.enabled():
        # Say plainly that nothing was saved, so no page can claim it was.
        return {"recorded": 0, "duplicates": 0, "status": "collection_disabled"}
    allowed = {o.strip() for o in get_settings().cfi_growth_allowed_origins.split(",") if o.strip()}
    if request.headers.get("origin") not in allowed:
        # Browser events come only from listed Rafiq pages. A missing or unknown Origin is refused.
        raise HTTPException(status_code=403, detail="Origin not allowed for Rafiq events")
    client = request.client.host if request.client else "unknown"
    try:
        gi.consume_rate_limit(db, client)
        gi.consume_rate_limit(db, client, scope="growth-day", limit=get_settings().cfi_growth_events_per_day,
                              window="day")
    except gi.RateLimited:
        db.commit()
        raise HTTPException(status_code=429, detail="Too many events", headers={"Retry-After": "60"})
    try:
        events = [schema.GrowthEvent(**raw) for raw in batch.events]
    except (ValidationError, TypeError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail="Event does not match the Rafiq event schema v1") from exc
    recorded = duplicates = 0
    try:
        for event in events:
            outcome = gi.record(db, event, origin="client")
            recorded += outcome == "recorded"
            duplicates += outcome == "duplicate"
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    gi.purge_expired(db)
    db.commit()
    return {"recorded": recorded, "duplicates": duplicates, "status": "ok"}


@router.get("/schema")
def get_schema():
    return {
        "event_version": schema.EVENT_VERSION,
        "events": schema.EVENTS,
        "client_events": sorted(schema.CLIENT_EVENTS),
        "allowed_values": {
            "source_platform": schema.SOURCE_PLATFORMS, "distribution_channel": schema.CHANNELS,
            "product_id": schema.PRODUCTS, "skill_id": schema.SKILLS, "event_status": schema.STATUSES,
            "problem_category": schema.PROBLEM_CATEGORIES, "industry_category": schema.INDUSTRIES,
            "research_category": schema.RESEARCH_CATEGORIES, "experiment_status": schema.EXPERIMENT_STATUSES,
            "language": schema.LANGUAGES,
        },
        "patterns": {"campaign_id": "lowercase slug, max 40", "identity_version": "semver",
                     "package_version": "semver", "event_id": "UUID v4"},
        "privacy": schema.PRIVACY,
        "stored": "Only daily aggregate counters. event_id is kept for the receipt window to drop duplicates.",
    }


@router.get("/client.js")
def client_js():
    return Response((STATIC / "rafiq-growth.js").read_text(encoding="utf-8"),
                    media_type="application/javascript")


def founder(request: Request, authorization: str | None = Header(default=None),
            db: Session = Depends(get_db)) -> Session:
    token = authorization.removeprefix("Bearer ").strip() if authorization else None
    action = request.url.path.rsplit("/", 1)[-1]
    try:
        gi.consume_rate_limit(db, request.client.host if request.client else "unknown", scope="founder", limit=20)
    except gi.RateLimited:
        gi.log_access(db, action, "rate_limited")
        db.commit()
        raise HTTPException(status_code=429, detail="Too many requests", headers={"Retry-After": "60"})
    if not gi.founder_token_ok(token):
        gi.log_access(db, action, "denied")
        db.commit()
        raise HTTPException(status_code=401, detail="Founder token required")
    gi.log_access(db, action, "allowed", {"query": dict(request.query_params)})
    db.commit()
    return db


ALLOWED_DAYS = (7, 30, 90, 365)


def _period(days: int, end: date | None) -> tuple[date, date]:
    """Fixed window lengths ending on a completed UTC day, to limit differencing between overlapping windows."""
    if days not in ALLOWED_DAYS:
        raise HTTPException(status_code=422, detail=f"days must be one of {ALLOWED_DAYS}")
    last_complete = datetime.now(timezone.utc).date() - timedelta(days=1)
    end = min(end or last_complete, last_complete)
    return end - timedelta(days=days - 1), end


@router.get("/founder", response_class=HTMLResponse)
def founder_page():
    return HTMLResponse((STATIC / "founder.html").read_text(encoding="utf-8"),
                        headers={"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                            "script-src 'self' 'unsafe-inline'; img-src 'self' data:",
                                 "X-Robots-Tag": "noindex"})


@router.get("/founder/summary")
def founder_summary(days: int = Query(30, ge=1, le=MAX_RANGE_DAYS), end: date | None = None,
                    db: Session = Depends(founder)):
    return gi.summary(db, *_period(days, end))


@router.get("/founder/insights")
def founder_insights(days: int = Query(30, ge=1, le=MAX_RANGE_DAYS), end: date | None = None,
                     db: Session = Depends(founder)):
    start, stop = _period(days, end)
    return {"period": {"start": start.isoformat(), "end": stop.isoformat()}, "insights": gi.insights(db, start, stop)}


@router.get("/founder/claims")
def founder_claims(days: int = Query(30, ge=1, le=MAX_RANGE_DAYS), end: date | None = None,
                   db: Session = Depends(founder)):
    return gi.claims(db, *_period(days, end))


@router.post("/founder/purge")
def founder_purge(db: Session = Depends(founder)):
    removed = gi.purge_expired(db)
    gi.log_access(db, "purge_result", "ok", removed)
    db.commit()
    return removed
