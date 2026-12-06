"""Google Sheets import and WhatsApp Cloud inbound adapters. Synthetic data, no network."""
import hashlib
import hmac

import httpx
import pytest

from cfi.services.connectors import google_sheets as sheets
from cfi.services.connectors import whatsapp_cloud as wa

SHEET_ID = "SYNTHETIC_SHEET_ID_12345"
TOKEN = "SYNTHETIC-ACCESS-SHEETS"


def _client(payload=None, status=200):
    def handler(request):
        return httpx.Response(status, json=payload if payload is not None else {})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sheet_rows_keep_only_mapped_columns_and_drop_personal_data():
    values = [
        ["external_id", "text", "rating", "occurred_at", "customer_name", "phone"],
        ["s-1", "Great latte", "5", "2026-11-02T09:00:00Z", "SYNTHETIC NAME", "SYNTHETIC PHONE"],
        ["", "No id row", "3", "", "SYNTHETIC NAME 2", "SYNTHETIC PHONE 2"],
        ["s-3", "", "1", "", "x", "y"],
    ]
    records = sheets.rows_to_records(SHEET_ID, values)
    assert [r["text"] for r in records] == ["Great latte", "No id row"]
    assert records[0] == {"external_id": "s-1", "text": "Great latte", "rating": 5,
                          "occurred_at": "2026-11-02T09:00:00Z"}
    assert records[1]["external_id"] == f"sheet:{SHEET_ID}:row:3"
    assert "SYNTHETIC NAME" not in str(records) and "SYNTHETIC PHONE" not in str(records)


def test_missing_text_header_is_refused():
    with pytest.raises(sheets.SheetsAPIError, match="header_missing_text_column"):
        sheets.rows_to_records(SHEET_ID, [["rating"], ["5"]])


def test_fetch_sends_bearer_token_and_bounded_range():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["Authorization"]
        seen["path"] = request.url.path
        return httpx.Response(200, json={"values": [["text"], ["Nice"]]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    records = sheets.fetch_rows(SHEET_ID, "Feedback!A1:D5000", TOKEN, client=client)
    assert records[0]["text"] == "Nice"
    assert seen["auth"] == f"Bearer {TOKEN}"
    assert seen["path"] == f"/v4/spreadsheets/{SHEET_ID}/values/Feedback!A1:D5000"


def test_provider_error_has_code_only():
    with pytest.raises(sheets.SheetsAPIError) as info:
        sheets.fetch_rows(SHEET_ID, "Sheet1!A1:B2", TOKEN, client=_client({"error": TOKEN}, 403))
    assert str(info.value) == "provider_http_403"


@pytest.mark.parametrize("bad_id", ["short", "has space in id 12345", "../../etc/passwd"])
def test_invalid_spreadsheet_id_refused(bad_id):
    with pytest.raises(ValueError, match="invalid_spreadsheet_id"):
        sheets.fetch_rows(bad_id, "Sheet1!A1:B2", TOKEN, client=_client({}))


def test_whatsapp_signature_accepts_valid_and_rejects_tampered_or_missing():
    secret = "SYNTHETIC-APP-SECRET"
    body = b'{"entry":[]}'
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert wa.verify_signature(secret, body, good) is True
    assert wa.verify_signature(secret, body + b" ", good) is False
    assert wa.verify_signature(secret, body, good.replace("sha256=", "sha1=")) is False
    assert wa.verify_signature(secret, body, None) is False
    assert wa.verify_signature("", body, good) is False


def test_whatsapp_extracts_only_text_messages_without_phone_numbers():
    payload = {"entry": [{"changes": [{"value": {
        "messages": [
            {"id": "wamid.SYN1", "type": "text", "from": "15550001111",
             "timestamp": "1767225600", "text": {"body": "Coffee was cold"}},
            {"id": "wamid.SYN2", "type": "image", "from": "15550002222", "timestamp": "1767225601"},
        ],
        "statuses": [{"id": "wamid.SYN1", "status": "delivered"}],
    }}]}]}
    records = wa.extract_text_messages(payload)
    assert len(records) == 1
    assert records[0]["external_id"] == "wamid.SYN1"
    assert records[0]["text"] == "Coffee was cold"
    assert records[0]["occurred_at"].startswith("2026-01-01T00:00:00")
    assert "15550001111" not in str(records)
