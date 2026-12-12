"""Google Play and App Store reviews through the official APIs only, read-only.

- Google Play: Google Play Developer API, reviews.list, OAuth bearer token from a service account
  the owner creates and grants access to their app.
- App Store: App Store Connect API, customerReviews, ES256 JWT signed with the owner's API key.

No scraping. No store web pages. Reviewer names are dropped; only rating, review text and time are kept.
Tokens and private keys never appear in records, logs or errors. Field names follow the official
references and must be confirmed against a live response from the owner's app before production use.
"""
import re
import time
from datetime import datetime, timezone

import httpx
import jwt

PLAY_BASE = "https://androidpublisher.googleapis.com/androidpublisher/v3"
ASC_BASE = "https://api.appstoreconnect.apple.com/v1"
PAGE_LIMIT_PLAY = 100
PAGE_LIMIT_ASC = 200
MAX_PAGES = 20
PACKAGE_NAME = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")
APP_ID = re.compile(r"^[0-9]{5,15}$")


class StoreAPIError(RuntimeError):
    """Short code only; never includes tokens, keys or response bodies."""


def _play_record(review: dict) -> dict:
    rid = review.get("reviewId")
    if not isinstance(rid, str) or not rid.strip():
        raise StoreAPIError("review_missing_id")
    comments = review.get("comments") or []
    user = next((c.get("userComment") for c in comments if isinstance(c, dict) and c.get("userComment")), None) or {}
    rating = user.get("starRating")
    record = {
        "external_id": f"play:{rid}",
        "rating": int(rating) if isinstance(rating, int) and 1 <= rating <= 5 else None,
        "text": user.get("text") if isinstance(user.get("text"), str) else "",
    }
    seconds = (user.get("lastModified") or {}).get("seconds")
    if seconds is not None:
        try:
            record["occurred_at"] = datetime.fromtimestamp(int(seconds), tz=timezone.utc).isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    return record


def _asc_record(item: dict) -> dict:
    rid = item.get("id")
    if not isinstance(rid, str) or not rid.strip():
        raise StoreAPIError("review_missing_id")
    attrs = item.get("attributes") or {}
    rating = attrs.get("rating")
    text = " ".join(x for x in (attrs.get("title"), attrs.get("body")) if isinstance(x, str) and x.strip())
    record = {
        "external_id": f"appstore:{rid}",
        "rating": int(rating) if isinstance(rating, int) and 1 <= rating <= 5 else None,
        "text": text,
    }
    created = attrs.get("createdDate")
    if isinstance(created, str):
        record["occurred_at"] = created
    return record


def fetch_play_reviews(package_name: str, access_token: str, client: httpx.Client | None = None) -> list[dict]:
    if not PACKAGE_NAME.match(package_name or ""):
        raise ValueError("invalid_package_name")
    if not access_token:
        raise ValueError("token_missing")
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    url = f"{PLAY_BASE}/applications/{package_name}/reviews"
    headers = {"Authorization": f"Bearer {access_token}"}
    params: dict = {"maxResults": PAGE_LIMIT_PLAY}
    records: list[dict] = []
    try:
        for _ in range(MAX_PAGES):
            response = http.get(url, params=params, headers=headers)
            if response.status_code != 200:
                raise StoreAPIError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(_play_record(item) for item in data.get("reviews", []))
            token = (data.get("tokenPagination") or {}).get("nextPageToken")
            if not token:
                return records
            params = {"maxResults": PAGE_LIMIT_PLAY, "token": token}
        raise StoreAPIError("page_limit_reached")
    finally:
        if owns:
            http.close()


def app_store_jwt(key_id: str, issuer_id: str, private_key_pem: str, now: int | None = None) -> str:
    """Short-lived ES256 token for App Store Connect. Valid for 10 minutes."""
    issued = int(now if now is not None else time.time())
    return jwt.encode(
        {"iss": issuer_id, "iat": issued, "exp": issued + 600, "aud": "appstoreconnect-v1"},
        private_key_pem,
        algorithm="ES256",
        headers={"kid": key_id, "typ": "JWT"},
    )


def fetch_app_store_reviews(app_id: str, token: str, client: httpx.Client | None = None) -> list[dict]:
    if not APP_ID.match(app_id or ""):
        raise ValueError("invalid_app_id")
    if not token:
        raise ValueError("token_missing")
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    url = f"{ASC_BASE}/apps/{app_id}/customerReviews"
    headers = {"Authorization": f"Bearer {token}"}
    params: dict = {"limit": PAGE_LIMIT_ASC, "sort": "-createdDate"}
    records: list[dict] = []
    try:
        for _ in range(MAX_PAGES):
            response = http.get(url, params=params, headers=headers)
            if response.status_code != 200:
                raise StoreAPIError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(_asc_record(item) for item in data.get("data", []))
            next_url = (data.get("links") or {}).get("next")
            if not next_url:
                return records
            # Follow the next link only on the App Store Connect host.
            if not str(next_url).startswith(f"{ASC_BASE}/"):
                raise StoreAPIError("unexpected_paging_host")
            url, params = str(next_url), None
        raise StoreAPIError("page_limit_reached")
    finally:
        if owns:
            http.close()
