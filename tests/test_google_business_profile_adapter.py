"""Google Business Profile reviews adapter, tested with a mock transport (no network)."""
import json

import httpx
import pytest

from cfi.services.connectors import google_business_profile as gbp

PARENT = "accounts/111/locations/222"
TOKEN = "SYNTHETIC-ACCESS-GBP"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _review(name, stars, comment, created="2026-11-01T10:00:00Z"):
    return {
        "name": f"{PARENT}/reviews/{name}",
        "starRating": stars,
        "comment": comment,
        "createTime": created,
        "reviewer": {"displayName": "SYNTHETIC PERSON"},
    }


def test_follows_pages_maps_ratings_and_drops_reviewer_name():
    calls = []

    def handler(request: httpx.Request):
        calls.append(request)
        if "pageToken" not in request.url.params:
            return httpx.Response(200, json={
                "reviews": [_review("r1", "FIVE", "Great coffee")],
                "nextPageToken": "page-2",
            })
        return httpx.Response(200, json={"reviews": [_review("r2", "TWO", "Slow service")]})

    records = gbp.fetch_reviews(PARENT, TOKEN, client=_client(handler))

    assert [r["rating"] for r in records] == [5, 2]
    assert records[0]["external_id"] == f"{PARENT}/reviews/r1"
    assert "SYNTHETIC PERSON" not in json.dumps(records)
    assert len(calls) == 2
    assert calls[0].headers["Authorization"] == f"Bearer {TOKEN}"
    assert calls[0].url.path == f"/v4/{PARENT}/reviews"


def test_unknown_star_rating_becomes_none_not_an_error():
    def handler(request):
        return httpx.Response(200, json={"reviews": [_review("r3", "STARS_UNSPECIFIED", "x")]})

    records = gbp.fetch_reviews(PARENT, TOKEN, client=_client(handler))
    assert records[0]["rating"] is None


def test_provider_error_reports_code_only_without_token():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "token echo SYNTHETIC-ACCESS-GBP"}})

    with pytest.raises(gbp.ConnectorAPIError) as info:
        gbp.fetch_reviews(PARENT, TOKEN, client=_client(handler))
    assert str(info.value) == "provider_http_401"
    assert TOKEN not in str(info.value)


def test_page_limit_is_an_explicit_failure_not_a_silent_partial(monkeypatch):
    monkeypatch.setattr(gbp, "MAX_PAGES", 2)

    def handler(request):
        return httpx.Response(200, json={"reviews": [_review("rx", "ONE", "x")], "nextPageToken": "more"})

    with pytest.raises(gbp.ConnectorAPIError, match="page_limit_reached"):
        gbp.fetch_reviews(PARENT, TOKEN, client=_client(handler))


@pytest.mark.parametrize("bad_parent", ["accounts/111", "../etc", "accounts/1/locations/2/extra"])
def test_invalid_parent_is_refused_before_any_request(bad_parent):
    def handler(request):
        raise AssertionError("no request should be sent")

    with pytest.raises(ValueError, match="invalid_location_parent"):
        gbp.fetch_reviews(bad_parent, TOKEN, client=_client(handler))
