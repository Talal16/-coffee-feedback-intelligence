"""Loyverse sales adapter with a mock transport. Synthetic data, no network."""
import httpx
import pytest

from cfi.services.connectors import loyverse

TOKEN = "SYNTHETIC-LOYVERSE-TOKEN"


def _receipt(number, total=120.5, cancelled=None):
    return {
        "receipt_number": number,
        "receipt_type": "SALE",
        "created_at": "2026-11-03T12:00:00.000Z",
        "total_money": total,
        "store_id": "store-synthetic-1",
        "cancelled_at": cancelled,
        "customer": {"name": "SYNTHETIC CUSTOMER", "phone_number": "SYNTHETIC PHONE"},
        "line_items": [{"item_name": "SYNTHETIC ITEM"}],
    }


def _client(pages, seen):
    def handler(request):
        seen.append(request)
        cursor = request.url.params.get("cursor")
        index = 0 if cursor is None else int(cursor)
        body = pages[index]
        return httpx.Response(200, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_follows_cursor_and_keeps_only_sales_fields():
    seen = []
    pages = [
        {"receipts": [_receipt("R-1")], "cursor": "1"},
        {"receipts": [_receipt("R-2", cancelled="2026-11-03T13:00:00.000Z")]},
    ]
    records = loyverse.fetch_sales(TOKEN, client=_client(pages, seen))
    assert [r["external_id"] for r in records] == ["R-1", "R-2"]
    assert records[1]["cancelled"] is True and records[0]["cancelled"] is False
    assert records[0]["total"] == 120.5 and records[0]["store_id"] == "store-synthetic-1"
    assert "SYNTHETIC CUSTOMER" not in str(records) and "SYNTHETIC PHONE" not in str(records)
    assert "SYNTHETIC ITEM" not in str(records)
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"
    assert seen[1].url.params["cursor"] == "1"


def test_filters_are_sent_as_query_parameters():
    seen = []
    pages = [{"receipts": []}]
    loyverse.fetch_sales(TOKEN, updated_since="2026-11-01T00:00:00.000Z", store_id="store-1",
                         client=_client(pages, seen))
    assert seen[0].url.params["updated_at_min"] == "2026-11-01T00:00:00.000Z"
    assert seen[0].url.params["store_id"] == "store-1"
    assert seen[0].url.params["limit"] == "250"


def test_rate_limit_is_an_explicit_code_without_token():
    def handler(request):
        return httpx.Response(429, json={"errors": [{"details": TOKEN}]})

    with pytest.raises(loyverse.LoyverseAPIError) as info:
        loyverse.fetch_sales(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert str(info.value) == "provider_http_429"
    assert TOKEN not in str(info.value)


def test_page_limit_is_explicit(monkeypatch):
    monkeypatch.setattr(loyverse, "MAX_PAGES", 2)

    def handler(request):
        return httpx.Response(200, json={"receipts": [_receipt("R-x")], "cursor": "more"})

    with pytest.raises(loyverse.LoyverseAPIError, match="page_limit_reached"):
        loyverse.fetch_sales(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_missing_token_is_refused_before_any_request():
    with pytest.raises(ValueError, match="token_missing"):
        loyverse.fetch_sales("", client=httpx.Client(transport=httpx.MockTransport(lambda r: 1 / 0)))
