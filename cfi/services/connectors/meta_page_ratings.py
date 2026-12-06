"""Facebook Page ratings adapter (Meta Graph API, read-only, Page access token).

Reads GET /{page-id}/ratings with bounded paging and maps each rating to a feedback record.
The reviewer object is dropped; only rating, review text and time are kept.

Requirements the owner must satisfy before enabling this connector (see
docs/integrations/META_PAGE_RATINGS.md): a Meta app with the page-read permissions needed
for this edge, a Page access token for the owner's Page, and Meta's review where required.
The response field names follow the Graph API Page ratings edge and must be confirmed
against a live response from the owner's Page before production use.
"""
import re

import httpx

GRAPH_VERSION = "v25.0"
API_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"
PAGE_ID = re.compile(r"^[0-9]{5,25}$")
PAGE_LIMIT = 100
MAX_PAGES = 20


class MetaAPIError(RuntimeError):
    """Short code only; never includes tokens or response bodies."""


def to_feedback_record(rating: dict) -> dict:
    created = rating.get("created_time")
    rid = rating.get("id") or (f"{created}" if created else None)
    if not isinstance(rid, str) or not rid.strip():
        raise MetaAPIError("rating_missing_id")
    value = rating.get("rating")
    record = {
        "external_id": rid,
        "rating": int(value) if isinstance(value, int) and 1 <= value <= 5 else None,
        "text": rating.get("review_text") if isinstance(rating.get("review_text"), str) else "",
    }
    if isinstance(created, str):
        record["occurred_at"] = created
    return record


def fetch_ratings(page_id: str, page_access_token: str, client: httpx.Client | None = None) -> list[dict]:
    if not PAGE_ID.match(page_id):
        raise ValueError("invalid_page_id")
    if not page_access_token:
        raise ValueError("token_missing")
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    url = f"{API_BASE}/{page_id}/ratings"
    headers = {"Authorization": f"Bearer {page_access_token}"}
    params: dict = {"limit": PAGE_LIMIT, "fields": "id,rating,review_text,created_time"}
    records: list[dict] = []
    try:
        for _ in range(MAX_PAGES):
            response = http.get(url, params=params, headers=headers)
            if response.status_code != 200:
                raise MetaAPIError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(to_feedback_record(item) for item in data.get("data", []))
            next_url = (data.get("paging") or {}).get("next")
            if not next_url:
                return records
            # Follow Meta's next link only when it points at the same Graph host.
            if not str(next_url).startswith(f"{API_BASE}/"):
                raise MetaAPIError("unexpected_paging_host")
            # Pass None so httpx keeps the query string already inside the next link.
            url, params = str(next_url), None
        raise MetaAPIError("page_limit_reached")
    finally:
        if owns:
            http.close()
