"""Meta WhatsApp Cloud API client (official Graph API only; no On-Premises API, no unofficial libraries).

Calls are made only from the API process with the owner's system-user token from the environment. The
token is never logged, stored in the database, or returned by any endpoint. Tests replace
`get_graph_client` with a fake, so CI makes no network calls to Meta.
"""
from dataclasses import dataclass

import httpx

from cfi.core.config import get_settings

GRAPH_BASE = "https://graph.facebook.com"
TIMEOUT_SECONDS = 10.0


class GraphError(Exception):
    """Carries only a short, non-secret reason. Never includes the token or the raw response body."""


@dataclass
class SendResult:
    wa_message_id: str


class CloudApiClient:
    def __init__(self, token: str, graph_version: str, transport: httpx.BaseTransport | None = None):
        self._token = token
        self._version = graph_version
        self._client = httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}"}

    def _post_message(self, phone_number_id: str, payload: dict) -> SendResult:
        url = f"{GRAPH_BASE}/{self._version}/{phone_number_id}/messages"
        try:
            response = self._client.post(url, headers=self._headers(), json={"messaging_product": "whatsapp", **payload})
        except httpx.HTTPError as exc:
            raise GraphError(f"transport:{exc.__class__.__name__}") from exc
        if response.status_code >= 400:
            raise GraphError(f"graph_http_{response.status_code}")
        messages = response.json().get("messages") or []
        if not messages or not isinstance(messages[0].get("id"), str):
            raise GraphError("graph_no_message_id")
        return SendResult(wa_message_id=messages[0]["id"])

    def send_text(self, phone_number_id: str, to_digits: str, body: str) -> SendResult:
        return self._post_message(phone_number_id, {
            "to": to_digits, "type": "text", "text": {"body": body, "preview_url": False},
        })

    def send_template(self, phone_number_id: str, to_digits: str, name: str, language: str) -> SendResult:
        return self._post_message(phone_number_id, {
            "to": to_digits, "type": "template",
            "template": {"name": name, "language": {"code": language}},
        })

    def list_templates(self, waba_id: str) -> list[dict]:
        url = f"{GRAPH_BASE}/{self._version}/{waba_id}/message_templates"
        rows: list[dict] = []
        params: dict | None = {"fields": "name,language,category,status", "limit": 100}
        for _ in range(20):  # bounded pagination
            try:
                response = self._client.get(url, headers=self._headers(), params=params)
            except httpx.HTTPError as exc:
                raise GraphError(f"transport:{exc.__class__.__name__}") from exc
            if response.status_code >= 400:
                raise GraphError(f"graph_http_{response.status_code}")
            body = response.json()
            rows.extend(body.get("data") or [])
            next_url = (body.get("paging") or {}).get("next")
            if not next_url:
                break
            url, params = next_url, None
        return rows


def get_graph_client() -> CloudApiClient:
    settings = get_settings()
    if not settings.whatsapp_access_token:
        raise GraphError("not_configured")
    return CloudApiClient(settings.whatsapp_access_token, settings.whatsapp_graph_version)
