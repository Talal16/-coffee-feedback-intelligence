"""Small synchronous client for the Coffee Feedback Intelligence REST API."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlsplit

import httpx


class CFIAPIError(RuntimeError):
    """An API error with the original HTTP status, detail and response headers."""

    def __init__(self, status_code: int, detail: Any, headers: Mapping[str, str] | None = None):
        self.status_code = status_code
        self.detail = detail
        self.headers = dict(headers or {})
        super().__init__(f"CFI API returned HTTP {status_code}: {detail}")


class CFIClient:
    """Tenant API client.

    Pass the API root, including /api/v1, and a tenant API key.
    Requests are not automatically retried: callers should use stable external IDs
    for ingestion and explicitly retry only operations designed to be idempotent.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("base_url must be an absolute HTTP(S) API URL")
        if not api_key or not api_key.strip():
            raise ValueError("api_key must not be empty")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "User-Agent": "cfi-python-sdk/0.1.0",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "CFIClient":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        normalized_path = path.lstrip("/")
        response = self._client.request(
            method, normalized_path, json=json, params=params, headers=headers
        )
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except (ValueError, AttributeError):
                detail = response.text
            raise CFIAPIError(response.status_code, detail, response.headers)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    # Feedback and analysis
    def create_feedback(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "feedback", json=dict(payload))

    def list_feedback(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return self.request("GET", "feedback", params={"limit": limit, "offset": offset})

    def get_latest_insights(self) -> dict[str, Any]:
        return self.request("GET", "insights/latest")

    def create_analysis_job(self) -> dict[str, Any]:
        return self.request("POST", "analysis/jobs")

    def get_analysis_job(self, job_id: str) -> dict[str, Any]:
        return self.request("GET", f"analysis/jobs/{job_id}")

    # Customers and orders
    def create_customer(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "customers", json=dict(payload))

    def list_customers(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return self.request("GET", "customers", params={"limit": limit, "offset": offset})

    def update_customer_consent(self, customer_id: str, consent_status: str) -> dict[str, Any]:
        return self.request(
            "PATCH", f"customers/{customer_id}/consent",
            json={"consent_status": consent_status},
        )

    def create_order(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "orders", json=dict(payload))

    def list_orders(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return self.request("GET", "orders", params={"limit": limit, "offset": offset})

    # Issues and catalog
    def create_issue(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "issues", json=dict(payload))

    def list_issues(self) -> list[dict[str, Any]]:
        return self.request("GET", "issues")

    def update_issue(self, issue_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", f"issues/{issue_id}", json=dict(payload))

    def create_branch(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "catalog/branches", json=dict(payload))

    def list_branches(self, *, include_inactive: bool = False) -> list[dict[str, Any]]:
        return self.request("GET", "catalog/branches", params={"include_inactive": include_inactive})

    def create_product(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.request("POST", "catalog/products", json=dict(payload))

    def list_products(self, *, include_inactive: bool = False) -> list[dict[str, Any]]:
        return self.request("GET", "catalog/products", params={"include_inactive": include_inactive})

    # Outbound webhooks
    def create_webhook_endpoint(self, url: str, event_types: list[str]) -> dict[str, Any]:
        """Create a subscription. Store the returned signing_secret; it is shown once."""
        return self.request(
            "POST", "webhooks/endpoints",
            json={"url": url, "event_types": event_types},
        )

    def list_webhook_endpoints(self) -> list[dict[str, Any]]:
        return self.request("GET", "webhooks/endpoints")

    def disable_webhook_endpoint(self, endpoint_id: str) -> None:
        self.request("DELETE", f"webhooks/endpoints/{endpoint_id}")

    def list_webhook_deliveries(
        self, endpoint_id: str, *, limit: int = 50, offset: int = 0
    ) -> list[dict[str, Any]]:
        return self.request(
            "GET", f"webhooks/endpoints/{endpoint_id}/deliveries",
            params={"limit": limit, "offset": offset},
        )

    def retry_webhook_delivery(self, delivery_id: str) -> dict[str, Any]:
        return self.request("POST", f"webhooks/deliveries/{delivery_id}/retry")
