"""Google Business Profile reviews adapter (official API, read-only).

Reads reviews for one location through the documented reviews.list method and maps them
to CFI feedback records. The reviewer's display name is deliberately not stored: only the
star rating, comment text and time are kept. Callers pass an already-decrypted access
token; this module never logs or returns it.

Endpoint: GET https://mybusiness.googleapis.com/v4/{parent}/reviews, where parent is
accounts/{account}/locations/{location}. Scope is listed in ProviderSpec and must be
confirmed by the owner before a deployment enables this connector.
"""
import re
from datetime import datetime

import httpx

API_BASE = "https://mybusiness.googleapis.com/v4"
PAGE_SIZE = 50
MAX_PAGES = 20
PARENT_PATTERN = re.compile(r"^accounts/[A-Za-z0-9_-]+/locations/[A-Za-z0-9_-]+$")
STAR_RATINGS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


class ConnectorAPIError(RuntimeError):
    """Raised with a short code only; never includes tokens or response bodies."""


def to_feedback_record(review: dict) -> dict:
    external_id = review.get("name")
    if not isinstance(external_id, str) or not external_id.strip():
        raise ConnectorAPIError("review_missing_id")
    rating = STAR_RATINGS.get(review.get("starRating", ""))
    comment = review.get("comment", "")
    if not isinstance(comment, str):
        comment = ""
    record = {"external_id": external_id, "rating": rating, "text": comment}
    created = review.get("createTime")
    if isinstance(created, str):
        datetime.fromisoformat(created.replace("Z", "+00:00"))  # validate, keep string
        record["occurred_at"] = created
    return record


def fetch_reviews(parent: str, access_token: str, client: httpx.Client | None = None) -> list[dict]:
    if not PARENT_PATTERN.match(parent):
        raise ValueError("invalid_location_parent")
    owns_client = client is None
    http = client or httpx.Client(timeout=15.0)
    headers = {"Authorization": f"Bearer {access_token}"}
    records: list[dict] = []
    page_token: str | None = None
    try:
        for _ in range(MAX_PAGES):
            params: dict = {"pageSize": PAGE_SIZE}
            if page_token:
                params["pageToken"] = page_token
            response = http.get(f"{API_BASE}/{parent}/reviews", params=params, headers=headers)
            if response.status_code != 200:
                raise ConnectorAPIError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(to_feedback_record(item) for item in data.get("reviews", []))
            page_token = data.get("nextPageToken")
            if not page_token:
                return records
        raise ConnectorAPIError("page_limit_reached")
    finally:
        if owns_client:
            http.close()
