"""Per-deployment connector gate.

Each deployment decides which connectors it may use. A connector is ready only when the
deployment enables it AND has its client id configured. Otherwise it is skipped without
error, so the rest of the platform keeps working. Nothing here reads or returns secrets.
"""
from dataclasses import dataclass

from cfi.services.oauth_flow import ProviderConfig


@dataclass(frozen=True)
class ConnectorSpec:
    key: str
    authorize_url: str
    scopes: tuple[str, ...]
    client_id_setting: str  # name of the Settings attribute holding the client id


# Known providers. Scopes must still be approved by the owner before use.
CONNECTOR_SPECS: dict[str, ConnectorSpec] = {
    "google_business_profile": ConnectorSpec(
        key="google_business_profile",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        scopes=("https://www.googleapis.com/auth/business.manage",),
        client_id_setting="cfi_gbp_client_id",
    ),
    "google_sheets": ConnectorSpec(
        key="google_sheets",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        scopes=("https://www.googleapis.com/auth/spreadsheets.readonly",),
        client_id_setting="cfi_google_sheets_client_id",
    ),
}


def enabled_keys(settings) -> set[str]:
    raw = getattr(settings, "cfi_connectors_enabled", "") or ""
    return {item.strip() for item in raw.split(",") if item.strip()}


def connector_status(settings) -> list[dict]:
    """Return one entry per known connector with a boolean readiness and a reason code."""
    enabled = enabled_keys(settings)
    rows = []
    for key, spec in CONNECTOR_SPECS.items():
        if key not in enabled:
            reason = "not_enabled_for_deployment"
        elif not getattr(settings, spec.client_id_setting, ""):
            reason = "missing_client_id"
        else:
            reason = "ready"
        rows.append({"provider": key, "ready": reason == "ready", "reason": reason})
    return rows


def ready_connectors(settings, redirect_uri: str) -> dict[str, ProviderConfig]:
    """Build ProviderConfig only for connectors that are ready. Skipped ones are omitted."""
    configs: dict[str, ProviderConfig] = {}
    for row in connector_status(settings):
        if not row["ready"]:
            continue
        spec = CONNECTOR_SPECS[row["provider"]]
        configs[spec.key] = ProviderConfig(
            name=spec.key,
            authorize_url=spec.authorize_url,
            client_id=getattr(settings, spec.client_id_setting),
            redirect_uri=redirect_uri,
            scopes=spec.scopes,
        )
    return configs
