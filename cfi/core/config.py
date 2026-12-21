from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "sqlite:///./cfi.db"
    cfi_tenant_api_keys: str = ""
    cfi_webhook_secrets: str = ""
    cfi_outbound_webhook_master_key: str = ""
    cfi_connector_encryption_key: str = ""
    # Comma-separated connector keys this deployment is eligible to use, e.g. "google_business_profile".
    cfi_connectors_enabled: str = ""
    cfi_gbp_client_id: str = ""
    cfi_google_sheets_client_id: str = ""
    # Operator-side OAuth client secrets. When set, owners never see or type a client secret:
    # they only press Connect and consent on the provider's own page.
    cfi_gbp_client_secret: str = ""
    cfi_google_sheets_client_secret: str = ""
    cfi_rate_limit_secret: str = ""
    # Signs OAuth state for connector authorization. Required before any connector can start.
    cfi_oauth_state_secret: str = ""
    cfi_api_rate_limit_per_minute: int = 300
    cfi_metrics_enabled: bool = False
    ai_provider: str = "none"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    analysis_stale_minutes: int = 60
    max_feedback_page_size: int = 100
    cfi_public_base_url: str = "http://localhost:8000"
    cfi_customer_portal_base_url: str = "http://localhost:5174"
    cfi_cors_origins: str = "http://localhost:5173,http://localhost:5174"
    cfi_external_ai_enabled: bool = False
    # Google sign-in (OIDC). All three must be set for /auth/google/* to work.
    cfi_google_oidc_client_id: str = ""
    cfi_google_oidc_client_secret: str = ""
    cfi_google_oidc_redirect_uri: str = ""
    cfi_dashboard_base_url: str = "http://localhost:5173"
    cfi_staff_pwa_base_url: str = "http://localhost:5175"
    cfi_session_ttl_hours: int = 8
    # HMAC key for the CSRF token bound to each session. Required when Google sign-in is enabled.
    cfi_session_secret: str = ""
    # Rafiq Growth Intelligence (aggregate product analytics, no tenant data). Off until the founder has
    # published the disclosure; see docs/privacy/GROWTH_DATA_INVENTORY.md.
    cfi_growth_collection_enabled: bool = False
    # Public, data-free MCP endpoint (/api/v1/mcp/public) that only displays Rafiq cards. Off until approved.
    cfi_public_mcp_enabled: bool = False
    # SHA-256 hex digest of the founder's dashboard token. Empty disables the founder dashboard.
    cfi_growth_founder_token_sha256: str = ""
    # Segments with fewer events than this are suppressed in the dashboard and claims.
    cfi_growth_min_cohort: int = 5
    # Provisional retention, pending legal review (days).
    cfi_growth_receipt_retention_days: int = 7
    cfi_growth_aggregate_retention_days: int = 760
    cfi_growth_access_log_retention_days: int = 365
    cfi_growth_events_per_minute: int = 60
    cfi_growth_events_per_day: int = 300
    # Rafiq-owned page origins allowed to send browser events. Empty refuses all browser events.
    cfi_growth_allowed_origins: str = ""
    # Owner WhatsApp channel (Meta Cloud API only). Each owner uses his own Meta app and WABA.
    whatsapp_access_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_graph_version: str = "v21.0"
    whatsapp_send_per_hour_limit: int = 200
    # The business WhatsApp number shown to the owner at hand-off (display only, e.g. +20 1xx xxx xxxx).
    whatsapp_display_number: str = ""
    assistant_name: str = "Rafiq"
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"


@lru_cache
def get_settings() -> Settings:
    return Settings()
