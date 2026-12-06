"""Per-deployment connector gate: ready only when enabled and configured; never raises."""
from cfi.core.config import Settings
from cfi.services.connector_registry import connector_status, ready_connectors

REDIRECT = "https://cfi.example.test/api/v1/connectors/callback"


def _status(settings):
    return {row["provider"]: row for row in connector_status(settings)}


def test_not_enabled_by_default_and_nothing_is_built():
    settings = Settings(cfi_connectors_enabled="", cfi_gbp_client_id="")
    row = _status(settings)["google_business_profile"]
    assert row == {"provider": "google_business_profile", "ready": False, "reason": "not_enabled_for_deployment"}
    assert ready_connectors(settings, REDIRECT) == {}


def test_enabled_without_client_id_is_skipped_not_an_error():
    settings = Settings(cfi_connectors_enabled="google_business_profile", cfi_gbp_client_id="")
    assert _status(settings)["google_business_profile"]["reason"] == "missing_client_id"
    assert ready_connectors(settings, REDIRECT) == {}


def test_enabled_and_configured_builds_provider_config():
    settings = Settings(cfi_connectors_enabled="google_business_profile", cfi_gbp_client_id="client-123")
    row = _status(settings)["google_business_profile"]
    assert row["ready"] is True
    configs = ready_connectors(settings, REDIRECT)
    cfg = configs["google_business_profile"]
    assert cfg.client_id == "client-123"
    assert cfg.authorize_url.startswith("https://")
    assert cfg.scopes == ("https://www.googleapis.com/auth/business.manage",)


def test_status_never_contains_secrets():
    settings = Settings(cfi_connectors_enabled="google_business_profile", cfi_gbp_client_id="client-123")
    text = repr(connector_status(settings))
    assert "client-123" not in text
