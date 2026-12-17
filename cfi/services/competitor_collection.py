"""Collect public opinion about confirmed competitors. Transport and cleaning only: no sentiment, no advice.

Two ways in, both stored in competitor_items and never in the owner's feedback table:
1. The owner pastes notes or uploads a CSV/XLSX.
2. One owner-approved public page at a time through the gates in connectors/public_web.py (allowlist, robots.txt,
   slow rate, no login, no CAPTCHA, nothing from Google). Only schema.org data the page itself publishes is read.

App stores are refused here. The official connectors (connectors/store_reviews.py) are the only app-store path, and
they return reviews only for apps the signed-in developer account owns.

Reviewer names are never read. Only the fields in ingest() are stored, and phone numbers, e-mails, handles and
links are removed from the text. A name typed inside a sentence cannot be detected reliably.
"""
import csv
import hashlib
import json
import re
import threading
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from io import BytesIO, StringIO
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.db.models import Competitor, CompetitorItem, CompetitorSource
from cfi.services.competitors import (
    CompetitorError, add_by_owner, clean_line, clean_link, name_key, require_confirmed, suggest,
)
from cfi.services.connectors import public_web
from cfi.services.outbound_webhooks import resolve_destination

KINDS = ("opinion", "feature")
MAX_TEXT = 2000
MAX_ROWS = 2000
MAX_ITEMS_PER_COMPETITOR = 5000
MAX_FILE_BYTES = 5 * 1024 * 1024
APP_STORE_HOSTS = ("apps.apple.com", "itunes.apple.com", "play.google.com")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_HANDLE = re.compile(r"(?<![\w@])@[\w.]{2,}")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_PROFILE_PATH = re.compile(r"/(?:user|users|profile|profiles|member|members|people|u|contrib)(?:/|$)", re.I)
_host_lock = threading.Lock()


def scrub(text) -> str:
    """Remove contact details and control characters. Keeps the opinion itself unchanged."""
    out = _EMAIL.sub("[removed]", str(text or ""))
    out = _URL.sub("[link]", out)
    out = _HANDLE.sub("[removed]", out)
    out = _PHONE.sub(lambda m: "[removed]" if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), out)
    return clean_line(out, MAX_TEXT)


def _item_link(url) -> str | None:
    if not str(url or "").strip():
        return None
    link = clean_link(url)
    parts = urlsplit(link)
    if _PROFILE_PATH.search(parts.path):  # a reviewer's profile page would identify a person
        return f"{parts.scheme}://{parts.netloc}/"
    return link


def _rating(value) -> int | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except ValueError as exc:
        raise CompetitorError("invalid_rating") from exc
    if not (number.is_integer() and 1 <= number <= 5):
        raise CompetitorError("invalid_rating")
    return int(number)


def _when(value) -> datetime | None:
    if value in (None, ""):
        return None
    if not isinstance(value, datetime):
        try:
            value = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None  # an unreadable date is unknown, never guessed
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _is_google(source: str, link: str | None) -> bool:
    host = (urlsplit(link).hostname or "") if link else ""
    return any(g in source.lower() for g in ("google", "جوجل", "قوقل")) or (bool(host) and public_web.is_google_host(host))


def ingest(db: Session, competitor: Competitor, rows: list[dict], default_source: str) -> dict:
    """Store opinions about one confirmed competitor. Unknown fields (reviewer name, photo, ...) are never stored."""
    require_confirmed(competitor)
    if len(rows) > MAX_ROWS:
        raise CompetitorError("too_many_rows")
    room = MAX_ITEMS_PER_COMPETITOR - db.query(CompetitorItem).filter_by(
        tenant_id=competitor.tenant_id, competitor_id=competitor.id).count()
    counts = {"received": len(rows), "stored": 0, "duplicates": 0, "refused_google": 0, "invalid": 0}
    for row in rows:
        try:
            text = scrub(row.get("text"))
            source = clean_line(row.get("source"), 80) or default_source
            link = _item_link(row.get("url"))
            kind = str(row.get("kind") or "opinion").strip().lower()
            rating = _rating(row.get("rating"))
        except CompetitorError:
            counts["invalid"] += 1
            continue
        if not text or kind not in KINDS:
            counts["invalid"] += 1
            continue
        if _is_google(source, link):
            counts["refused_google"] += 1
            continue
        if counts["stored"] >= room:
            raise CompetitorError("competitor_item_limit")
        when = _when(row.get("occurred_at"))
        digest = hashlib.sha256(json.dumps(
            [kind, source, link, rating, text, when.isoformat() if when else None], ensure_ascii=False
        ).encode()).hexdigest()
        try:
            with db.begin_nested():
                db.add(CompetitorItem(
                    id=str(uuid4()), tenant_id=competitor.tenant_id, competitor_id=competitor.id, kind=kind,
                    source=source, source_url=link, rating=rating, text=text, occurred_at=when,
                    collected_at=datetime.now(timezone.utc), content_hash=digest))
                db.flush()
            counts["stored"] += 1
        except IntegrityError:
            counts["duplicates"] += 1
    return counts


def ingest_by_name(db: Session, tenant_id: str, rows: list[dict], default_source: str = "owner_upload") -> dict:
    """Rows carry a `competitor` column. Rows about anyone the owner has not confirmed are not stored."""
    confirmed = {c.name_key: c for c in db.query(Competitor).filter_by(tenant_id=tenant_id, status="confirmed").all()}
    groups: dict[str, list[dict]] = {}
    not_confirmed: dict[str, int] = {}
    for row in rows:
        label = clean_line(row.get("competitor"), 160)
        if name_key(label) in confirmed:
            groups.setdefault(name_key(label), []).append(row)
        else:
            not_confirmed[label or "?"] = not_confirmed.get(label or "?", 0) + 1
    results = {confirmed[k].name: ingest(db, confirmed[k], g, default_source) for k, g in groups.items()}
    return {"competitors": results, "not_confirmed": not_confirmed}


def parse_table(filename: str, raw: bytes) -> list[dict]:
    """CSV or XLSX to rows with lower-case headers. Formulas are refused, never evaluated."""
    if len(raw) > MAX_FILE_BYTES:
        raise CompetitorError("file_too_large")
    lowered = (filename or "").lower()
    try:
        if lowered.endswith(".csv"):
            reader = csv.reader(StringIO(raw.decode("utf-8-sig")))
            head = [h.strip().lower() for h in next(reader, [])]
            values = []
            for record in reader:
                if len(values) >= MAX_ROWS:
                    raise CompetitorError("too_many_rows")
                values.append(record)
        elif lowered.endswith(".xlsx"):
            from openpyxl import load_workbook
            book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            try:
                rows = book.worksheets[0].iter_rows(max_col=30)
                head = [str(c.value or "").strip().lower() for c in next(rows, [])]
                values = []
                for cells in rows:
                    if any(c.data_type == "f" for c in cells):
                        raise CompetitorError("formula_not_allowed")
                    if len(values) >= MAX_ROWS:
                        raise CompetitorError("too_many_rows")
                    values.append([c.value for c in cells])
            finally:
                book.close()
        else:
            raise CompetitorError("use_csv_or_xlsx")
    except CompetitorError:
        raise
    except Exception as exc:  # malformed uploads fail in many library-specific ways
        raise CompetitorError("file_unreadable") from exc
    if "text" not in head:
        raise CompetitorError("text_column_required")
    return [dict(zip(head, r)) for r in values if any(v not in (None, "") for v in r)]


def load_research_file(db: Session, tenant_id: str, rows: list[dict], confirmed_names: list[str],
                       actor: str) -> dict:
    """One local file with Rafiq's research and the opinions it found, for the try-out on the owner's computer.

    `confirmed_names` are the competitors the owner said yes to. Everyone else stays a suggestion, and the opinions
    about them are not stored.
    """
    first: dict[str, dict] = {}
    for row in rows:
        label = clean_line(row.get("competitor"), 160)
        if not label:
            continue
        entry = first.setdefault(name_key(label), {"name": label, "links": [], "evidence_links": []})
        for field, column in (("area", "area"), ("business_type", "type"), ("price_level", "price_level"),
                              ("reason", "reason")):
            entry[field] = entry.get(field) or clean_line(row.get(column), 600)
        for field, column in (("links", "link"), ("evidence_links", "evidence_url")):
            if str(row.get(column) or "").strip():
                entry[field].append(str(row[column]).strip())
    yes = {name_key(n): n for n in confirmed_names if clean_line(n, 160)}
    incomplete = []
    for key, entry in first.items():
        if key in yes:
            add_by_owner(db, tenant_id, "owner", actor, entry)
        elif entry["reason"] and entry["evidence_links"]:
            suggest(db, tenant_id, [entry])
        else:
            incomplete.append(entry["name"])
    for key, label in yes.items():
        if key not in first:
            add_by_owner(db, tenant_id, "owner", actor, {"name": label})
    opinions = [r for r in rows if str(r.get("text") or "").strip()]
    return {**ingest_by_name(db, tenant_id, opinions), "missing_reason_or_evidence": incomplete}


# --- Owner-approved public pages ---------------------------------------------------------------------------

def approve_source(db: Session, competitor: Competitor, role: str, actor: str, url: str,
                   terms_permit: bool) -> CompetitorSource:
    """The owner names one page and attests that the site's terms permit reading it."""
    if role != "owner":
        raise PermissionError("Only the owner approves a page")
    require_confirmed(competitor)
    if not terms_permit:
        raise CompetitorError("owner_must_attest_terms")
    link = clean_link(url)
    parts = urlsplit(link)
    host = parts.hostname.lower()
    if host in APP_STORE_HOSTS:
        raise CompetitorError("app_store_official_connector_only")
    if public_web.is_google_host(host):
        raise CompetitorError("google_property_blocked")
    if parts.scheme != "https" or parts.port not in (None, 443):
        raise CompetitorError("https_page_required")
    existing = db.query(CompetitorSource).filter_by(tenant_id=competitor.tenant_id, competitor_id=competitor.id)
    row = existing.filter_by(url=link).one_or_none()
    if row is not None:
        return row
    if existing.count() >= public_web.MAX_PAGES:
        raise CompetitorError("too_many_pages")
    row = CompetitorSource(id=str(uuid4()), tenant_id=competitor.tenant_id, competitor_id=competitor.id, url=link,
                           host=host, approved_by=actor, approved_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    return row


class PublicOnlyTransport(httpx.BaseTransport):
    """Connects only to a validated public IP (the webhook SSRF guard) and stops reading at the page size limit."""

    def __init__(self):
        self._inner = httpx.HTTPTransport(retries=0)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        try:
            destination = resolve_destination(str(request.url))
        except HTTPException as exc:
            raise httpx.ConnectError("destination_refused") from exc
        pinned = httpx.Request(request.method, destination.pinned_url, headers={
            "Host": destination.host, "User-Agent": request.headers.get("User-Agent", ""),
            "Accept-Encoding": "identity"},
            extensions={**request.extensions, "sni_hostname": destination.host})
        response = self._inner.handle_request(pinned)
        body = bytearray()
        try:
            for chunk in response.stream:
                body += chunk
                if len(body) >= public_web.MAX_BYTES:
                    break
        finally:
            response.close()
        keep = {k: v for k, v in response.headers.items() if k.lower() in ("content-type", "location")}
        return httpx.Response(response.status_code, headers=keep, content=bytes(body[:public_web.MAX_BYTES]))

    def close(self) -> None:
        self._inner.close()


def _claim_host(db: Session, source: CompetitorSource, now: datetime) -> None:
    """One request per host per MIN_HOST_DELAY_SECONDS, across every business on this server."""
    with _host_lock:
        last = db.query(func.max(CompetitorSource.last_run_at)).filter(CompetitorSource.host == source.host).scalar()
        if last is not None:
            last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
            if (now - last).total_seconds() < public_web.MIN_HOST_DELAY_SECONDS:
                raise CompetitorError("rate_limited_wait")
        source.last_run_at, source.last_result = now, "started"
        db.commit()


def collect_source(db: Session, competitor: Competitor, source: CompetitorSource,
                   client: httpx.Client | None = None) -> dict:
    """Read one approved page now. Commits. A refusal is recorded and reported, never worked around."""
    require_confirmed(competitor)
    _claim_host(db, source, datetime.now(timezone.utc))
    http = client or httpx.Client(transport=PublicOnlyTransport(), timeout=15.0, follow_redirects=False)
    try:
        page = public_web.fetch_page_text(source.url, {source.host}, client=http)
        rows = extract_structured(page, source.url)
        counts = ingest(db, competitor, rows[:MAX_ROWS], source.host)
        result = "ok" if rows else "no_structured_reviews_on_page"
    except (public_web.CollectionRefused, CompetitorError) as exc:
        counts, result = {"received": 0, "stored": 0}, str(exc)
    finally:
        if client is None:
            http.close()
    source.last_result = result[:80]
    db.commit()
    return {"result": result, **counts}


class _JsonLd(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.blocks: list[str] = []
        self._in = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self._in = (dict(attrs).get("type") or "").strip().lower() == "application/ld+json"
            if self._in:
                self.blocks.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in = False

    def handle_data(self, data):
        if self._in:
            self.blocks[-1] += data


def _types(node: dict) -> set[str]:
    value = node.get("@type")
    return {str(v).rsplit("/", 1)[-1] for v in (value if isinstance(value, list) else [value]) if v}


def _ld_rating(node) -> int | None:
    """schema.org ratings are 1-5 unless bestRating says otherwise; a 10-point scale is halved."""
    if not isinstance(node, dict):
        return None
    try:
        value, best = float(node.get("ratingValue")), float(node.get("bestRating") or 5)
    except (TypeError, ValueError):
        return None
    if best not in (5.0, 10.0):
        return None
    value = value * 5 / best
    return max(1, min(5, int(value + 0.5))) if 0 < value <= 5 else None


def extract_structured(html: str, page_url: str) -> list[dict]:
    """Reviews, offers and amenities the page publishes as schema.org JSON-LD. The author is never read."""
    parser = _JsonLd()
    parser.feed(html)
    rows: list[dict] = []
    stack: list = []
    for block in parser.blocks:
        try:
            stack.append(json.loads(block))
        except (ValueError, RecursionError):
            continue
    visited = 0
    while stack and visited < 20000:
        node = stack.pop()
        visited += 1
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            types = _types(node)
            if types & {"Review", "UserReview"}:
                body = node.get("reviewBody") or node.get("description")
                if isinstance(body, str) and body.strip():
                    rows.append({"kind": "opinion", "text": body, "rating": _ld_rating(node.get("reviewRating")),
                                 "occurred_at": node.get("datePublished"), "url": page_url})
                continue
            if "Offer" in types or "LocationFeatureSpecification" in types:
                label = node.get("name") or node.get("description")
                if isinstance(label, str) and label.strip() and node.get("value") is not False:
                    rows.append({"kind": "feature", "text": label[:200], "url": page_url})
            stack.extend(v for k, v in node.items() if k != "author" and isinstance(v, (dict, list)))
    return rows


MAX_PUBLIC_PAGES_PER_RUN = 3


def collect_approved_pages(db: Session, tenant_id: str) -> list[dict]:
    rows = (db.query(CompetitorSource, Competitor)
            .join(Competitor, (Competitor.id == CompetitorSource.competitor_id)
                  & (Competitor.tenant_id == CompetitorSource.tenant_id))
            .filter(CompetitorSource.tenant_id == tenant_id, Competitor.status == "confirmed")
            .order_by(CompetitorSource.last_run_at.asc().nullsfirst(), CompetitorSource.id).all())
    results = []
    hosts: set[str] = set()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
    for source, competitor in rows:
        base = {"name": competitor.name, "host": source.host, "source_id": source.id}
        last = source.last_run_at
        if last and not last.tzinfo:
            last = last.replace(tzinfo=timezone.utc)
        if last and last >= cutoff:
            results.append({**base, "status": "already_checked", "result": source.last_result})
        elif source.host in hosts or len(hosts) >= MAX_PUBLIC_PAGES_PER_RUN:
            results.append({**base, "status": "deferred", "result": "page_batch_limit"})
        else:
            hosts.add(source.host)
            try:
                outcome = collect_source(db, competitor, source)
            except CompetitorError as exc:
                db.rollback()
                results.append({**base, "status": "skipped", "result": str(exc)})
                continue
            results.append({**base, **outcome, "status": "checked" if outcome["result"] == "ok" else "unavailable"})
    return results
