import pytest

from cfi.services.oauth_flow import ProviderConfig, build_authorization, verify_state

SECRET = "x" * 40
PROVIDER = ProviderConfig(
    name="example-provider",
    authorize_url="https://auth.example.com/authorize",
    client_id="client-id-placeholder",
    redirect_uri="https://cfi.example.com/api/v1/connectors/example-provider/callback",
    scopes=("reviews.read",),
)


def _state_from(url: str) -> str:
    from urllib.parse import parse_qs, urlparse
    return parse_qs(urlparse(url).query)["state"][0]


def test_authorization_url_has_pkce_state_and_explicit_scope():
    url, verifier = build_authorization(PROVIDER, "tenant-a", SECRET, now=1_000_000)
    assert url.startswith("https://auth.example.com/authorize?")
    assert "code_challenge_method=S256" in url
    assert "scope=reviews.read" in url
    assert verifier and verifier not in url


def test_state_is_bound_to_tenant_and_provider():
    url, _ = build_authorization(PROVIDER, "tenant-a", SECRET, now=1_000_000)
    state = _state_from(url)
    assert verify_state(SECRET, state, "tenant-a", "example-provider", now=1_000_100)["tenant_id"] == "tenant-a"
    with pytest.raises(ValueError):
        verify_state(SECRET, state, "tenant-b", "example-provider", now=1_000_100)
    with pytest.raises(ValueError):
        verify_state(SECRET, state, "tenant-a", "other-provider", now=1_000_100)


def test_tampered_or_expired_state_is_rejected():
    url, _ = build_authorization(PROVIDER, "tenant-a", SECRET, now=1_000_000)
    state = _state_from(url)
    with pytest.raises(ValueError):
        verify_state(SECRET, state[:-2] + "AA", "tenant-a", "example-provider", now=1_000_100)
    with pytest.raises(ValueError):
        verify_state(SECRET, state, "tenant-a", "example-provider", now=1_000_000 + 601)


def test_provider_config_rejects_non_https_and_broad_scopes():
    with pytest.raises(ValueError):
        ProviderConfig("p", "http://auth.example.com", "c", "https://cfi.example.com/cb", ("r",))
    with pytest.raises(ValueError):
        ProviderConfig("p", "https://auth.example.com", "c", "https://cfi.example.com/cb", ())
    with pytest.raises(ValueError):
        ProviderConfig("p", "https://auth.example.com", "c", "https://cfi.example.com/cb", ("a b",))
