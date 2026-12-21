"""Google Business Profile: list the accounts and locations an owner's grant can reach.

Official APIs only (no scraping), read-only calls, bounded pagination:
- Account Management API v1  GET /v1/accounts                     (pageSize max 20)
- Business Information API v1 GET /v1/{account}/locations          (readMask required, max 100)
A location is eligible for review collection only when Google reports the owner has Voice of
Merchant (metadata.hasVoiceOfMerchant). Everything else is returned as an exclusion with a reason,
never silently dropped. Branch mapping is decided by the owner, never by name or proximity.
Callers pass a decrypted access token; it is never logged or returned.
"""
import re

import httpx

ACCOUNTS_URL = "https://mybusinessaccountmanagement.googleapis.com/v1/accounts"
INFO_BASE = "https://mybusinessbusinessinformation.googleapis.com/v1"
ACCOUNTS_PAGE_SIZE = 20
LOCATIONS_PAGE_SIZE = 100
MAX_ACCOUNT_PAGES = 5
MAX_LOCATION_PAGES = 10
READ_MASK = "name,title,storefrontAddress,metadata"
ACCOUNT_NAME = re.compile(r"^accounts/[A-Za-z0-9_-]+$")
LOCATION_NAME = re.compile(r"^locations/[A-Za-z0-9_-]+$")
# Google returns 403 / 429 with zero quota until the project's API access is approved.
ACCESS_NOT_APPROVED = {403, 429}


class GBPDiscoveryError(RuntimeError):
    """Short code only; never includes tokens or response bodies."""


def _get(http: httpx.Client, url: str, params: dict, token: str) -> dict:
    response = http.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
    if response.status_code in ACCESS_NOT_APPROVED:
        raise GBPDiscoveryError("gbp_api_access_not_approved")
    if response.status_code == 401:
        raise GBPDiscoveryError("grant_expired_or_revoked")
    if response.status_code != 200:
        raise GBPDiscoveryError(f"provider_http_{response.status_code}")
    return response.json()


def _paged(http, url, params, token, items_key, max_pages):
    items, token_param, partial = [], None, False
    for page in range(max_pages):
        query = dict(params)
        if token_param:
            query["pageToken"] = token_param
        data = _get(http, url, query, token)
        found = data.get(items_key) or []
        if isinstance(found, list):
            items.extend(item for item in found if isinstance(item, dict))
        token_param = data.get("nextPageToken")
        if not token_param:
            break
        if page == max_pages - 1:
            partial = True
    return items, partial


def _address(location: dict) -> str:
    address = location.get("storefrontAddress") or {}
    lines = address.get("addressLines") or []
    parts = [*(line for line in lines if isinstance(line, str)), address.get("locality") or ""]
    return ", ".join(part for part in parts if part)[:200]


def discover(access_token: str, client: httpx.Client | None = None) -> dict:
    """Return {"locations": [...eligible...], "excluded": [...], "partial": bool,
    "accounts_seen": int}. Each location carries account, location name, title, address."""
    owns = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        accounts, partial = _paged(http, ACCOUNTS_URL, {"pageSize": ACCOUNTS_PAGE_SIZE},
                                   access_token, "accounts", MAX_ACCOUNT_PAGES)
        eligible, excluded = [], []
        for account in accounts:
            account_name = account.get("name")
            if not isinstance(account_name, str) or not ACCOUNT_NAME.match(account_name):
                continue
            locations, more = _paged(
                http, f"{INFO_BASE}/{account_name}/locations",
                {"pageSize": LOCATIONS_PAGE_SIZE, "readMask": READ_MASK},
                access_token, "locations", MAX_LOCATION_PAGES,
            )
            partial = partial or more
            for location in locations:
                name = location.get("name")
                if not isinstance(name, str) or not LOCATION_NAME.match(name):
                    continue
                entry = {
                    "account": account_name,
                    "location": name,
                    "parent": f"{account_name}/{name}",
                    "title": str(location.get("title") or "")[:160],
                    "address": _address(location),
                }
                if (location.get("metadata") or {}).get("hasVoiceOfMerchant") is True:
                    eligible.append(entry)
                else:
                    excluded.append({**entry, "reason": "not_verified_or_no_voice_of_merchant"})
        return {"locations": eligible, "excluded": excluded, "partial": partial,
                "accounts_seen": len(accounts)}
    finally:
        if owns:
            http.close()


def validate_selection(selections: list, discovered: dict, branch_ids: set[str]) -> list[dict]:
    """Keep only owner-confirmed pairs of an eligible location and an active branch of this
    tenant. Raises ValueError with a short code on anything else (no partial saves)."""
    if not isinstance(selections, list) or len(selections) > 200:
        raise ValueError("invalid_selection")
    eligible = {item["parent"] for item in discovered.get("locations", [])}
    seen_locations, result = set(), []
    for item in selections:
        if not isinstance(item, dict):
            raise ValueError("invalid_selection")
        parent, branch_id = item.get("parent"), item.get("branch_id")
        if item.get("confirmed") is not True:
            raise ValueError("mapping_not_confirmed")
        if parent not in eligible:
            raise ValueError("location_not_eligible")
        if branch_id not in branch_ids:
            raise ValueError("unknown_branch")
        if parent in seen_locations:
            raise ValueError("duplicate_location")
        seen_locations.add(parent)
        result.append({"parent": parent, "branch_id": branch_id})
    return result
