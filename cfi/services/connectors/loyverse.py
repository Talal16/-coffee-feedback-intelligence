"""Loyverse sales adapter (official API, read-only, personal access token).

Lists receipts with cursor pagination and returns normalized sales records. Only the
fields needed for sales reporting are kept: receipt number, type, total, time, store, and
whether it was cancelled. Customer data and line items are not stored. Sales are not
customer feedback, so these records do not go into the feedback pipeline.

Endpoint: GET https://api.loyverse.com/v1.0/receipts
  query: updated_at_min (ISO 8601), store_id, limit (1..250), cursor
  response: {"receipts": [...], "cursor": "..."}; the last page has no cursor
  auth: Authorization: Bearer <token>
  limit: 300 requests per 300 seconds per account (HTTP 429 when exceeded)
"""
from datetime import datetime

import httpx

API_BASE = "https://api.loyverse.com/v1.0"
PAGE_LIMIT = 250
MAX_PAGES = 40


class LoyverseAPIError(RuntimeError):
    """Short code only; never includes tokens or response bodies."""


def _normalize(receipt: dict) -> dict:
    number = receipt.get("receipt_number")
    if not isinstance(number, str) or not number.strip():
        raise LoyverseAPIError("receipt_missing_number")
    created = receipt.get("created_at")
    if isinstance(created, str):
        datetime.fromisoformat(created.replace("Z", "+00:00"))  # validate; keep string
    total = receipt.get("total_money")
    return {
        "external_id": number,
        "receipt_type": receipt.get("receipt_type"),
        "total": float(total) if isinstance(total, (int, float)) else None,
        "occurred_at": created if isinstance(created, str) else None,
        "store_id": receipt.get("store_id") if isinstance(receipt.get("store_id"), str) else None,
        "cancelled": receipt.get("cancelled_at") is not None,
    }


def fetch_sales(access_token: str, *, updated_since: str | None = None, store_id: str | None = None,
                client: httpx.Client | None = None) -> list[dict]:
    if not access_token:
        raise ValueError("token_missing")
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    headers = {"Authorization": f"Bearer {access_token}"}
    records: list[dict] = []
    cursor: str | None = None
    try:
        for _ in range(MAX_PAGES):
            params: dict = {"limit": PAGE_LIMIT}
            if updated_since:
                params["updated_at_min"] = updated_since
            if store_id:
                params["store_id"] = store_id
            if cursor:
                params["cursor"] = cursor
            response = http.get(f"{API_BASE}/receipts", params=params, headers=headers)
            if response.status_code != 200:
                raise LoyverseAPIError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(_normalize(item) for item in data.get("receipts", []))
            cursor = data.get("cursor")
            if not cursor:
                return records
        raise LoyverseAPIError("page_limit_reached")
    finally:
        if owns:
            http.close()
