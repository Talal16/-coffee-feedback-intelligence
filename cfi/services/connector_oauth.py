"""Connector authorization: start the owner's sign-in and complete the callback.

The PKCE verifier is stored encrypted on the tenant's connector account while the owner signs
in at the provider, then cleared the first time the callback uses it. A connection becomes
"connected" only after the provider's token exchange succeeds for this tenant.
Errors are short codes; secrets, codes and verifiers are never logged or returned.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import ConnectorAccount
from cfi.services.audit import record_audit_event
from cfi.services.connector_config import client_secret, ready_providers
from cfi.services.connector_platform import get_account, record_verified_connection
from cfi.services.connector_registry import CONNECTOR_SPECS, ready_connectors
from cfi.services.connector_tokens import decrypt_tokens, encrypt_tokens
from cfi.services.oauth_exchange import TokenExchangeError, exchange_code
from cfi.services.oauth_flow import build_authorization, peek_state_tenant, verify_state


class ConnectorOAuthError(RuntimeError):
    """Carries a short code only."""


def redirect_uri_for(settings, provider: str) -> str:
    return f"{settings.cfi_public_base_url.rstrip('/')}/api/v1/connectors/{provider}/callback"


def _require_state_secret(settings) -> str:
    if not settings.cfi_oauth_state_secret:
        raise ConnectorOAuthError("state_secret_not_configured")
    return settings.cfi_oauth_state_secret


def start_authorization(db: Session, *, tenant_id: str, provider: str, settings) -> str:
    """Return the provider's authorization URL and store the PKCE verifier for the callback."""
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    state_secret = _require_state_secret(settings)
    if provider not in ready_providers(db, tenant_id):
        raise ConnectorOAuthError("connector_not_ready")
    configs = ready_connectors(settings, redirect_uri_for(settings, provider))
    config = configs.get(provider)
    if config is None:
        raise ConnectorOAuthError("connector_not_ready")
    try:
        url, verifier = build_authorization(config, tenant_id, state_secret)
    except ValueError as exc:
        raise ConnectorOAuthError("redirect_must_be_https") from exc

    now = datetime.now(timezone.utc)
    account = get_account(db, tenant_id, provider)
    if account is None:
        # Placeholder row until a verified connection replaces it. Tokens stay empty.
        account = ConnectorAccount(
            id=str(uuid4()), tenant_id=tenant_id, provider=provider, status="pending",
            scopes=[], encrypted_tokens=encrypt_tokens({}),
        )
        db.add(account)
    account.pending_verifier_encrypted = encrypt_tokens({"code_verifier": verifier})
    account.pending_started_at = now
    db.commit()
    return url


def complete_authorization(db: Session, *, provider: str, code: str, state: str, settings) -> dict:
    """Verify state, exchange the code, and record the connection. Returns a short result."""
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    state_secret = _require_state_secret(settings)
    try:
        tenant_id = peek_state_tenant(state)
        verify_state(state_secret, state, tenant_id, provider)
    except ValueError as exc:
        raise ConnectorOAuthError("invalid_state") from exc

    account = get_account(db, tenant_id, provider)
    if account is None or not account.pending_verifier_encrypted:
        raise ConnectorOAuthError("no_pending_authorization")
    verifier = decrypt_tokens(account.pending_verifier_encrypted)["code_verifier"]
    # One use only: clear before the exchange so a replayed callback cannot reuse it.
    account.pending_verifier_encrypted = None
    account.pending_started_at = None
    db.commit()

    if provider not in ready_providers(db, tenant_id):
        raise ConnectorOAuthError("connector_not_ready")
    secret = client_secret(db, tenant_id, provider)
    if not secret:
        raise ConnectorOAuthError("client_secret_missing")
    spec = CONNECTOR_SPECS[provider]
    client_id = getattr(settings, spec.client_id_setting)
    try:
        tokens = exchange_code(
            provider, code=code, code_verifier=verifier,
            redirect_uri=redirect_uri_for(settings, provider),
            client_id=client_id, client_secret=secret,
        )
    except TokenExchangeError as exc:
        account.last_error_code = str(exc)[:60]
        db.commit()
        raise ConnectorOAuthError(str(exc)[:60]) from exc
    except ValueError as exc:
        raise ConnectorOAuthError(str(exc)[:60]) from exc

    # The token exchange succeeded for this tenant, so the grant is verified.
    record_verified_connection(
        db, tenant_id=tenant_id, provider=provider, scopes=list(spec.scopes), tokens=tokens,
        enabled_keys=ready_providers(db, tenant_id), verified=True,
    )
    record_audit_event(db, tenant_id, "connector.connected", "connector_account", provider,
                       {"scope_count": len(spec.scopes)})
    db.commit()
    return {"provider": provider, "status": "connected"}
