"""Facebook Page ratings adapter with a mock transport. Synthetic data, no network."""
import httpx
import pytest

from cfi.services.connectors import meta_page_ratings as meta

PAGE = "1234567890"
TOKEN = "SYNTHETIC-PAGE-TOKEN"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_follows_next_link_and_drops_reviewer():
    seen = []
    next_url = f"{meta.API_BASE}/{PAGE}/ratings?after=abc"

    def handler(request):
        seen.append(request)
        if "after" not in request.url.params:
            return httpx.Response(200, json={
                "data": [{"id": "rt-1", "rating": 5, "review_text": "SYNTHETIC great",
                          "created_time": "2026-11-05T10:00:00+0000",
                          "reviewer": {"name": "SYNTHETIC PERSON"}}],
                "paging": {"next": next_url}})
        return httpx.Response(200, json={"data": [{"id": "rt-2", "rating": 2, "review_text": "x"}]})

    records = meta.fetch_ratings(PAGE, TOKEN, client=_client(handler))
    assert [r["rating"] for r in records] == [5, 2]
    assert "SYNTHETIC PERSON" not in str(records)
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"
    assert seen[1].url.params["after"] == "abc"


def test_next_link_to_another_host_is_refused():
    def handler(request):
        return httpx.Response(200, json={"data": [{"id": "rt-1", "rating": 4}],
                                         "paging": {"next": "https://evil.example.test/x"}})

    with pytest.raises(meta.MetaAPIError, match="unexpected_paging_host"):
        meta.fetch_ratings(PAGE, TOKEN, client=_client(handler))


def test_provider_error_is_code_only():
    def handler(request):
        return httpx.Response(403, json={"error": {"message": TOKEN}})

    with pytest.raises(meta.MetaAPIError) as info:
        meta.fetch_ratings(PAGE, TOKEN, client=_client(handler))
    assert str(info.value) == "provider_http_403" and TOKEN not in str(info.value)


@pytest.mark.parametrize("bad", ["page name", "12", "1234567890/../x"])
def test_invalid_page_id_refused(bad):
    with pytest.raises(ValueError, match="invalid_page_id"):
        meta.fetch_ratings(bad, TOKEN, client=_client(lambda r: 1 / 0))
