"""Generic declarative connector runner for read-only, cursor-paginated REST sources.

A connector is described by a spec (data, not code). Business analysts assemble a spec
from the provider's documentation and the owner's answers; no per-provider code is needed.
The runner only issues HTTPS GET requests to the spec's base URL and maps response fields
through a fixed whitelist of transforms.

Spec shape:
{
  "key": "loyverse",
  "base_url": "https://api.loyverse.com/v1.0",
  "list": {
    "path": "/receipts",
    "items_key": "receipts",
    "cursor_key": "cursor",            # response field holding the next cursor
    "cursor_param": "cursor",          # query parameter used to send it back
    "page_param": "limit", "page_size": 250, "max_pages": 40,
    "filters": {"since": "updated_at_min", "store_id": "store_id"}   # setting -> query param
  },
  "fields": {                           # output field -> {"path": "dotted.path", "transform": "..."}
    "external_id": {"path": "receipt_number", "required": true},
    "total": {"path": "total_money", "transform": "number"},
    "occurred_at": {"path": "created_at", "transform": "iso_datetime"},
    "cancelled": {"path": "cancelled_at", "transform": "is_set"}
  }
}
"""
import re
from datetime import datetime
from urllib.parse import urlparse

import httpx

MAX_PAGE_SIZE = 250
MAX_PAGES_LIMIT = 100
TRANSFORMS = {"none", "number", "iso_datetime", "is_set"}
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
FIELD_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
PATH_PATTERN = re.compile(r"^[A-Za-z0-9_.]{1,120}$")
QUERY_PATTERN = re.compile(r"^[a-z_][a-z0-9_]{0,40}$")


class SpecError(ValueError):
    """Raised when a spec is invalid. Messages name the problem, never a secret."""


class ProviderError(RuntimeError):
    """Short code only; never includes tokens or response bodies."""


def _check_https_base(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SpecError("base_url_must_be_https")
    host = parsed.hostname.lower()
    if host in {"localhost"} or host.endswith(".local") or re.match(r"^[0-9.]+$", host) or ":" in host:
        raise SpecError("base_url_host_not_allowed")


def validate_spec(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise SpecError("spec_must_be_object")
    key = spec.get("key", "")
    if not isinstance(key, str) or not KEY_PATTERN.match(key):
        raise SpecError("invalid_key")
    _check_https_base(spec.get("base_url", ""))

    lst = spec.get("list")
    if not isinstance(lst, dict):
        raise SpecError("list_section_required")
    if not isinstance(lst.get("path"), str) or not lst["path"].startswith("/") or ".." in lst["path"]:
        raise SpecError("invalid_list_path")
    if not isinstance(lst.get("items_key"), str) or not PATH_PATTERN.match(lst["items_key"]):
        raise SpecError("invalid_items_key")
    for name in ("cursor_key", "cursor_param", "page_param"):
        value = lst.get(name)
        if value is not None and (not isinstance(value, str) or not QUERY_PATTERN.match(value)):
            raise SpecError(f"invalid_{name}")
    size = lst.get("page_size", 50)
    if not isinstance(size, int) or not 1 <= size <= MAX_PAGE_SIZE:
        raise SpecError("invalid_page_size")
    pages = lst.get("max_pages", 20)
    if not isinstance(pages, int) or not 1 <= pages <= MAX_PAGES_LIMIT:
        raise SpecError("invalid_max_pages")
    for setting, param in (lst.get("filters") or {}).items():
        if not QUERY_PATTERN.match(setting) or not QUERY_PATTERN.match(param):
            raise SpecError("invalid_filter")

    fields = spec.get("fields")
    if not isinstance(fields, dict) or "external_id" not in fields:
        raise SpecError("fields_must_include_external_id")
    for name, rule in fields.items():
        if not FIELD_PATTERN.match(name) or not isinstance(rule, dict):
            raise SpecError("invalid_field")
        if not PATH_PATTERN.match(rule.get("path", "")):
            raise SpecError("invalid_field_path")
        if rule.get("transform", "none") not in TRANSFORMS:
            raise SpecError("unknown_transform")
    return spec


def _dig(item: dict, path: str):
    value = item
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def _apply(value, transform: str):
    if transform == "number":
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    if transform == "iso_datetime":
        if isinstance(value, str):
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return value
        return None
    if transform == "is_set":
        return value is not None
    return value


def map_item(spec: dict, item: dict) -> dict:
    record = {}
    for name, rule in spec["fields"].items():
        value = _apply(_dig(item, rule["path"]), rule.get("transform", "none"))
        if rule.get("required") and (value is None or value == ""):
            raise ProviderError("required_field_missing")
        record[name] = value
    return record


def fetch(spec: dict, token: str, settings: dict | None = None,
          client: httpx.Client | None = None) -> list[dict]:
    validate_spec(spec)
    if not token:
        raise ValueError("token_missing")
    lst = spec["list"]
    settings = settings or {}
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    url = spec["base_url"].rstrip("/") + lst["path"]
    headers = {"Authorization": f"Bearer {token}"}
    records: list[dict] = []
    cursor = None
    try:
        for _ in range(lst.get("max_pages", 20)):
            params = {}
            if lst.get("page_param"):
                params[lst["page_param"]] = lst.get("page_size", 50)
            for setting, param in (lst.get("filters") or {}).items():
                if settings.get(setting) not in (None, ""):
                    params[param] = settings[setting]
            if cursor and lst.get("cursor_param"):
                params[lst["cursor_param"]] = cursor
            response = http.get(url, params=params, headers=headers)
            if response.status_code != 200:
                raise ProviderError(f"provider_http_{response.status_code}")
            data = response.json()
            records.extend(map_item(spec, item) for item in data.get(lst["items_key"], []))
            cursor = data.get(lst.get("cursor_key", "cursor")) if lst.get("cursor_key") else None
            if not cursor:
                return records
        raise ProviderError("page_limit_reached")
    finally:
        if owns:
            http.close()
