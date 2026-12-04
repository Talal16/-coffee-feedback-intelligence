import httpx
import pytest

from cfi_client import CFIAPIError, CFIClient


def test_client_sends_bearer_token_and_creates_feedback():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["authorization"] = request.headers["Authorization"]
        seen["body"] = request.read()
        return httpx.Response(201, json={"status": "accepted", "records_collected": 1})

    client = CFIClient(
        "https://api.example.com/api/v1/",
        "tenant-secret",
        transport=httpx.MockTransport(handler),
    )
    result = client.create_feedback({
        "source": "pos",
        "external_id": "receipt-100",
        "rating": 5,
        "text": "Great coffee",
    })
    assert result["status"] == "accepted"
    assert seen["url"] == "https://api.example.com/api/v1/feedback"
    assert seen["authorization"] == "Bearer tenant-secret"
    assert b'"external_id":"receipt-100"' in seen["body"]
    client.close()


def test_api_error_preserves_status_detail_and_headers():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"detail": "Tenant API request limit exceeded"},
            headers={"Retry-After": "17"},
        )

    with CFIClient(
        "https://api.example.com/api/v1",
        "tenant-secret",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(CFIAPIError) as raised:
            client.list_feedback()
    assert raised.value.status_code == 429
    assert raised.value.detail == "Tenant API request limit exceeded"
    assert raised.value.headers["retry-after"] == "17"


def test_client_handles_204_and_webhook_delivery_paths():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        return httpx.Response(204)

    with CFIClient(
        "https://api.example.com/api/v1",
        "tenant-secret",
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.disable_webhook_endpoint("endpoint-1") is None
    assert seen == [("DELETE", "/api/v1/webhooks/endpoints/endpoint-1")]


@pytest.mark.parametrize(
    "base_url,api_key,timeout",
    [
        ("not-a-url", "secret", 15),
        ("https://api.example.com", "", 15),
        ("https://api.example.com", "secret", 0),
    ],
)
def test_client_validates_configuration(base_url, api_key, timeout):
    with pytest.raises(ValueError):
        CFIClient(base_url, api_key, timeout=timeout)
