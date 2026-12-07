"""Google Sheets import adapter (official API, read-only).

Reads one bounded range with spreadsheets.values.get and maps rows to CFI feedback
records. The first row is a header. Only these columns are kept: text (required),
rating, occurred_at, external_id. Any other column (names, phone numbers, emails) is
ignored, so personal details in the sheet are not stored. Callers pass an already
decrypted access token; it is never logged or returned in errors.

Endpoint: GET https://sheets.googleapis.com/v4/spreadsheets/{spreadsheetId}/values/{range}
"""
import re
from datetime import datetime

import httpx

API_BASE = "https://sheets.googleapis.com/v4/spreadsheets"
MAX_ROWS = 5000
SPREADSHEET_ID = re.compile(r"^[A-Za-z0-9_-]{10,100}$")
A1_RANGE = re.compile(r"^[A-Za-z0-9_ .'!:$-]{1,80}$")
KEPT_COLUMNS = ("external_id", "text", "rating", "occurred_at")


class SheetsAPIError(RuntimeError):
    """Raised with a short code only; never includes tokens or response bodies."""


def _cell(row: list, index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return str(row[index]).strip()


def rows_to_records(spreadsheet_id: str, values: list[list]) -> list[dict]:
    if not values:
        return []
    header = [str(h).strip().lower() for h in values[0]]
    if "text" not in header:
        raise SheetsAPIError("header_missing_text_column")
    index = {name: header.index(name) for name in KEPT_COLUMNS if name in header}
    body = values[1:]
    if len(body) > MAX_ROWS:
        raise SheetsAPIError("row_limit_exceeded")

    records = []
    for offset, row in enumerate(body, start=2):
        text = _cell(row, index.get("text"))
        if not text:
            continue
        record = {"text": text}
        ext = _cell(row, index.get("external_id"))
        record["external_id"] = ext or f"sheet:{spreadsheet_id}:row:{offset}"
        rating = _cell(row, index.get("rating"))
        if rating:
            try:
                record["rating"] = int(float(rating))
            except ValueError:
                record["rating"] = None
        when = _cell(row, index.get("occurred_at"))
        if when:
            datetime.fromisoformat(when.replace("Z", "+00:00"))  # validate; keep string
            record["occurred_at"] = when
        records.append(record)
    return records


def fetch_rows(spreadsheet_id: str, a1_range: str, access_token: str,
               client: httpx.Client | None = None) -> list[dict]:
    if not SPREADSHEET_ID.match(spreadsheet_id):
        raise ValueError("invalid_spreadsheet_id")
    if not A1_RANGE.match(a1_range):
        raise ValueError("invalid_range")
    owns_client = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        response = http.get(
            f"{API_BASE}/{spreadsheet_id}/values/{a1_range}",
            params={"majorDimension": "ROWS", "valueRenderOption": "FORMATTED_VALUE"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if response.status_code != 200:
            raise SheetsAPIError(f"provider_http_{response.status_code}")
        values = response.json().get("values", [])
        return rows_to_records(spreadsheet_id, values)
    finally:
        if owns_client:
            http.close()
