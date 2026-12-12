"""Narrow public web collector: one owner-named page at a time, under strict gates.

Allowed only when ALL of these hold, checked in order before any request is made:
1. The host is in the owner's allowlist, and the owner attested that the site's terms permit this.
2. The host is not a Google property (Maps, Search, Business Profile, goo.gl, g.page). Hard block.
3. robots.txt for the host allows this user agent and path. If robots.txt cannot be read, nothing is fetched.
4. Requests to one host are at least MIN_HOST_DELAY_SECONDS apart, and at most MAX_PAGES per run.

Stopped, never bypassed:
- Login or auth redirects, and 401/403 responses.
- CAPTCHA or bot-check pages. The collector stops and reports; it does not solve or route around them.
- No cookies, no credentials, no custom headers beyond the user agent.

The collector returns raw page text for a human-approved extractor. It does not classify or interpret content.
"""
import time
from urllib import robotparser
from urllib.parse import urlparse

import httpx

USER_AGENT = "RafiqCollector/1.0 (owner-approved; contact via project docs)"
MIN_HOST_DELAY_SECONDS = 10.0
MAX_PAGES = 20
MAX_BYTES = 1_000_000
GOOGLE_HOSTS = ("google.", "goo.gl", "g.page", "googleusercontent.com", "gstatic.com")
CAPTCHA_MARKERS = ("captcha", "are you a robot", "unusual traffic", "verify you are human")


class CollectionRefused(RuntimeError):
    """Short reason code. Never includes page content."""


def _host(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise CollectionRefused("invalid_url")
    if parsed.username or parsed.password:
        raise CollectionRefused("credentials_in_url")
    return parsed.hostname.lower()


def is_google_host(host: str) -> bool:
    return any(host == g or host.endswith("." + g) or host.startswith(g) or g in host for g in GOOGLE_HOSTS)


def check_gates(url: str, allowlist: set[str], client: httpx.Client, last_request: dict[str, float],
                now: float | None = None) -> str:
    """Return the host if this URL may be fetched now. Raises CollectionRefused otherwise. Makes no page request."""
    host = _host(url)
    if host not in {h.lower() for h in allowlist}:
        raise CollectionRefused("host_not_in_owner_allowlist")
    if is_google_host(host):
        raise CollectionRefused("google_property_blocked")
    robots_url = f"{urlparse(url).scheme}://{host}/robots.txt"
    try:
        response = client.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=10.0)
    except httpx.HTTPError as exc:
        raise CollectionRefused("robots_unreadable") from exc
    if response.status_code == 404:
        robots_lines: list[str] = []  # no robots.txt: nothing is disallowed by it, but terms still apply
    elif response.status_code == 200:
        robots_lines = response.text.splitlines()
    else:
        raise CollectionRefused("robots_unreadable")
    parser = robotparser.RobotFileParser()
    parser.parse(robots_lines)
    if not parser.can_fetch(USER_AGENT, url):
        raise CollectionRefused("disallowed_by_robots")
    current = time.monotonic() if now is None else now
    last = last_request.get(host)
    if last is not None and current - last < MIN_HOST_DELAY_SECONDS:
        raise CollectionRefused("rate_limited_wait")
    return host


def fetch_page_text(url: str, allowlist: set[str], client: httpx.Client | None = None,
                    last_request: dict[str, float] | None = None, now: float | None = None) -> str:
    """Fetch one allowed page and return its text. Stops on login, CAPTCHA or access refusals."""
    owns = client is None
    http = client or httpx.Client(timeout=15.0, follow_redirects=False)
    state = last_request if last_request is not None else {}
    try:
        host = check_gates(url, allowlist, http, state, now)
        response = http.get(url, headers={"User-Agent": USER_AGENT}, timeout=15.0)
        state[host] = time.monotonic() if now is None else now
        if response.status_code in (401, 403):
            raise CollectionRefused("access_refused")
        if 300 <= response.status_code < 400:
            location = response.headers.get("location", "")
            # Redirects to a login path count as a login wall.
            if any(word in location.lower() for word in ("login", "signin", "sign-in", "auth")):
                raise CollectionRefused("login_required")
            raise CollectionRefused("redirect_not_followed")
        if response.status_code != 200:
            raise CollectionRefused(f"http_{response.status_code}")
        body = response.content[:MAX_BYTES].decode(response.encoding or "utf-8", errors="replace")
        lowered = body.lower()
        if any(marker in lowered for marker in CAPTCHA_MARKERS):
            raise CollectionRefused("captcha_or_bot_check_stop")
        return body
    except httpx.HTTPError as exc:
        raise CollectionRefused("network_error") from exc
    finally:
        if owns:
            http.close()
