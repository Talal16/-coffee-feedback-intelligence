"""Public web collector gates: allowlist, Google block, robots.txt, rate, login/CAPTCHA stops. No network."""
import httpx
import pytest

from cfi.services.connectors import public_web as pw

ALLOW = {"reviews.example-cafe.test"}


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def _robots(text="User-agent: *\nAllow: /\n", status=200):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(status, text=text)
        raise AssertionError(f"unexpected request {request.url}")
    return handler


def test_host_outside_owner_allowlist_is_refused_before_any_request():
    def handler(request):
        raise AssertionError("no request expected")
    with pytest.raises(pw.CollectionRefused, match="host_not_in_owner_allowlist"):
        pw.fetch_page_text("https://other.test/page", ALLOW, client=_client(handler))


@pytest.mark.parametrize("url", [
    "https://maps.google.com/place/x", "https://www.google.com/search?q=cafe",
    "https://goo.gl/abc", "https://g.page/cafe",
])
def test_google_properties_are_blocked_even_if_allowlisted(url):
    def handler(request):
        raise AssertionError("no request expected")
    with pytest.raises(pw.CollectionRefused, match="google_property_blocked"):
        pw.fetch_page_text(url, {pw._host(url)}, client=_client(handler))


def test_credentials_in_url_are_refused():
    with pytest.raises(pw.CollectionRefused, match="credentials_in_url"):
        pw.fetch_page_text("https://user:pass@reviews.example-cafe.test/x", ALLOW, client=_client(lambda r: 1 / 0))


def test_robots_disallow_stops_the_fetch():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /reviews\n")
        raise AssertionError("page must not be requested")
    with pytest.raises(pw.CollectionRefused, match="disallowed_by_robots"):
        pw.fetch_page_text("https://reviews.example-cafe.test/reviews", ALLOW, client=_client(handler))


def test_unreadable_robots_means_nothing_is_fetched():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(500)
        raise AssertionError("page must not be requested")
    with pytest.raises(pw.CollectionRefused, match="robots_unreadable"):
        pw.fetch_page_text("https://reviews.example-cafe.test/reviews", ALLOW, client=_client(handler))


def test_second_request_to_same_host_waits_for_the_delay():
    state = {}
    responses = _robots()

    def handler(request):
        if request.url.path == "/robots.txt":
            return responses(request)
        return httpx.Response(200, text="page one")

    client = _client(handler)
    assert pw.fetch_page_text("https://reviews.example-cafe.test/a", ALLOW, client=client,
                              last_request=state, now=1000.0) == "page one"
    with pytest.raises(pw.CollectionRefused, match="rate_limited_wait"):
        pw.fetch_page_text("https://reviews.example-cafe.test/b", ALLOW, client=client,
                           last_request=state, now=1000.0 + pw.MIN_HOST_DELAY_SECONDS - 1)
    assert pw.fetch_page_text("https://reviews.example-cafe.test/c", ALLOW, client=client,
                              last_request=state, now=1000.0 + pw.MIN_HOST_DELAY_SECONDS) == "page one"


@pytest.mark.parametrize("status,location,reason", [
    (302, "https://reviews.example-cafe.test/login?next=/x", "login_required"),
    (401, "", "access_refused"),
    (403, "", "access_refused"),
    (302, "https://reviews.example-cafe.test/other", "redirect_not_followed"),
])
def test_login_and_access_walls_stop_the_collector(status, location, reason):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        headers = {"location": location} if location else {}
        return httpx.Response(status, headers=headers, text="")
    with pytest.raises(pw.CollectionRefused, match=reason):
        pw.fetch_page_text("https://reviews.example-cafe.test/x", ALLOW, client=_client(handler))


def test_captcha_page_stops_and_is_not_returned():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text="<html>Please complete the CAPTCHA to continue</html>")
    with pytest.raises(pw.CollectionRefused, match="captcha_or_bot_check_stop"):
        pw.fetch_page_text("https://reviews.example-cafe.test/x", ALLOW, client=_client(handler))


def test_allowed_page_is_fetched_with_identifying_agent_and_no_cookies():
    seen = {}

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        seen["ua"] = request.headers.get("user-agent")
        seen["cookie"] = request.headers.get("cookie")
        return httpx.Response(200, text="<html>Great coffee</html>")

    text = pw.fetch_page_text("https://reviews.example-cafe.test/x", ALLOW, client=_client(handler))
    assert "Great coffee" in text
    assert seen["ua"] == pw.USER_AGENT and seen["cookie"] is None
