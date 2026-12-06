"""Generic declarative connector runner: validation, mapping, pagination. Mock transport only."""
import httpx
import pytest

from cfi.services.connectors import declarative as d
from cfi.services.connectors.specs import LOYVERSE_RECEIPTS

TOKEN = "SYNTHETIC-DECLARATIVE-TOKEN"


def _spec(**overrides):
    spec = {
        "key": "example_pos",
        "base_url": "https://pos.example.test/api",
        "list": {"path": "/orders", "items_key": "orders", "cursor_key": "next",
                 "cursor_param": "page_token", "page_param": "size", "page_size": 100,
                 "max_pages": 5, "filters": {"since": "modified_after"}},
        "fields": {"external_id": {"path": "id", "required": True},
                   "total": {"path": "amounts.total", "transform": "number"},
                   "occurred_at": {"path": "placed_at", "transform": "iso_datetime"}},
    }
    spec.update(overrides)
    return spec


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("base", ["http://pos.example.test", "https://localhost/x",
                                  "https://10.0.0.5/api", "https://[::1]/api", "ftp://x.test"])
def test_non_https_or_internal_hosts_are_refused(base):
    with pytest.raises(d.SpecError):
        d.validate_spec(_spec(base_url=base))


def test_bad_path_transform_and_key_are_refused():
    with pytest.raises(d.SpecError, match="invalid_list_path"):
        d.validate_spec(_spec(list={**_spec()["list"], "path": "/../secrets"}))
    with pytest.raises(d.SpecError, match="unknown_transform"):
        d.validate_spec(_spec(fields={"external_id": {"path": "id", "transform": "eval"}}))
    with pytest.raises(d.SpecError, match="invalid_key"):
        d.validate_spec(_spec(key="Bad Key!"))
    with pytest.raises(d.SpecError, match="fields_must_include_external_id"):
        d.validate_spec(_spec(fields={"total": {"path": "t"}}))


def test_generic_runner_paginates_filters_and_maps_fields():
    seen = []

    def handler(request):
        seen.append(request)
        if "page_token" not in request.url.params:
            return httpx.Response(200, json={"orders": [
                {"id": "o-1", "amounts": {"total": 42}, "placed_at": "2026-11-04T08:00:00Z"}],
                "next": "t2"})
        return httpx.Response(200, json={"orders": [
            {"id": "o-2", "amounts": {"total": "x"}, "placed_at": None}]})

    records = d.fetch(_spec(), TOKEN, settings={"since": "2026-11-01"}, client=_client(handler))
    assert records == [
        {"external_id": "o-1", "total": 42.0, "occurred_at": "2026-11-04T08:00:00Z"},
        {"external_id": "o-2", "total": None, "occurred_at": None},
    ]
    assert seen[0].url.params["size"] == "100"
    assert seen[0].url.params["modified_after"] == "2026-11-01"
    assert seen[1].url.params["page_token"] == "t2"
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"


def test_required_field_missing_is_an_error_code_not_silent():
    def handler(request):
        return httpx.Response(200, json={"orders": [{"amounts": {"total": 1}}]})

    with pytest.raises(d.ProviderError, match="required_field_missing"):
        d.fetch(_spec(), TOKEN, client=_client(handler))


def test_provider_error_is_code_only_and_page_limit_explicit(monkeypatch):
    def denied(request):
        return httpx.Response(403, json={"echo": TOKEN})

    with pytest.raises(d.ProviderError) as info:
        d.fetch(_spec(), TOKEN, client=_client(denied))
    assert str(info.value) == "provider_http_403" and TOKEN not in str(info.value)

    def endless(request):
        return httpx.Response(200, json={"orders": [{"id": "x"}], "next": "more"})

    with pytest.raises(d.ProviderError, match="page_limit_reached"):
        d.fetch(_spec(list={**_spec()["list"], "max_pages": 2}), TOKEN, client=_client(endless))


def test_loyverse_expressed_as_a_spec_maps_like_the_dedicated_adapter():
    def handler(request):
        return httpx.Response(200, json={"receipts": [
            {"receipt_number": "R-9", "receipt_type": "SALE", "total_money": 80,
             "created_at": "2026-11-03T12:00:00.000Z", "store_id": "s-1",
             "cancelled_at": None, "customer": {"name": "SYNTHETIC CUSTOMER"}}]})

    records = d.fetch(LOYVERSE_RECEIPTS, TOKEN, client=_client(handler))
    assert records == [{"external_id": "R-9", "receipt_type": "SALE", "total": 80.0,
                        "occurred_at": "2026-11-03T12:00:00.000Z", "store_id": "s-1",
                        "cancelled": False}]
    assert "SYNTHETIC CUSTOMER" not in str(records)
