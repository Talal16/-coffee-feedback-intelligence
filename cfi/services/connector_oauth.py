"""Connector authorization: start the owner's sign-in, complete the callback, disconnect.

One authorization is one server-side transaction, stored encrypted on the tenant's connector
account and bound to:
- the tenant and provider (signed state),
- a nonce carried in the state and checked against the transaction,
- the authenticated principal who started it (session or managed API key, re-checked on callback),
- the initiating browser (a one-time begin link sets an HttpOnly, SameSite=Lax cookie whose hash
  the callback must present),
- an expiry and the approved callback URL.
The transaction is used once. A connection becomes "connected" only after the provider's token
exchange succeeds AND the provider confirms every required scope was granted.
Errors are short codes; secrets, codes, verifiers and raw callbacks are never logged or returned.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import APIKey, ConnectorAccount
from cfi.services.audit import record_audit_event
from cfi.services.connector_config import client_secret, ready_providers, update_settings
from cfi.services.connector_platform import get_account, record_verified_connection
from cfi.services.connector_registry import CONNECTOR_SPECS, ready_connectors
from cfi.services.connector_tokens import decrypt_tokens, encrypt_tokens
from cfi.services.oauth_exchange import TokenExchangeError, exchange_code, revoke_token
from cfi.services.oauth_flow import (
    build_authorization,
    peek_state_tenant,
    sign_state,
    verify_state,
)

BEGIN_TTL_SECONDS = 120
ADMIN_ROLES = {"admin", "owner"}
# Settings a disconnect erases with the grant: the location choices and collection consent.
GRANT_BOUND_SETTINGS = ("gbp_locations", "collection_authorized", "collection_authorized_at")


class ConnectorOAuthError(RuntimeError):
    """Carries a short code only."""


def redirect_uri_for(settings, provider: str) -> str:
    return f"{settings.cfi_public_base_url.rstrip('/')}/api/v1/connectors/{provider}/callback"


def binding_cookie_name(provider: str) -> str:
    return f"cfi_oauth_{provider}"


def _require_state_secret(settings) -> str:
    if not settings.cfi_oauth_state_secret:
        raise ConnectorOAuthError("state_secret_not_configured")
    return settings.cfi_oauth_state_secret


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _initiator(principal) -> dict:
    if principal.role not in ADMIN_ROLES:
        raise ConnectorOAuthError("admin_role_required")
    if getattr(principal, "auth_session_id", None):
        return {"kind": "session", "id": principal.auth_session_id}
    if getattr(principal, "api_key_id", None):
        return {"kind": "api_key", "id": principal.api_key_id}
    return {"kind": "deployment_key", "id": ""}


def _initiator_still_valid(db: Session, tenant_id: str, initiator: dict) -> bool:
    kind, ident = initiator.get("kind"), initiator.get("id")
    now = _now()
    if kind == "session":
        from cfi.db.models import AuthSession  # local import: model lives with Google sign-in

        row = db.get(AuthSession, ident)
        if row is None or row.tenant_id != tenant_id or row.revoked_at is not None:
            return False
        expires = _aware(row.expires_at)
        return row.role in ADMIN_ROLES and (expires is None or expires > now)
    if kind == "api_key":
        key = db.get(APIKey, ident)
        if key is None or key.tenant_id != tenant_id or key.revoked_at is not None:
            return False
        expires = _aware(key.expires_at)
        return key.role in ADMIN_ROLES and (expires is None or expires > now)
    return kind == "deployment_key"


def _load_txn(account: ConnectorAccount | None) -> dict | None:
    if account is None or not account.pending_verifier_encrypted:
        return None
    return decrypt_tokens(account.pending_verifier_encrypted)


def _save_txn(account: ConnectorAccount, txn: dict | None) -> None:
    account.pending_verifier_encrypted = encrypt_tokens(txn) if txn is not None else None
    if txn is None:
        account.pending_started_at = None


def _expired(account: ConnectorAccount, ttl: int) -> bool:
    started = _aware(account.pending_started_at)
    return started is None or _now() - started > timedelta(seconds=ttl)


def start_authorization(db: Session, *, tenant_id: str, provider: str, settings,
                        principal) -> str:
    """Create the transaction and return a one-time begin link on this API.

    The owner's browser opens the link; it sets the browser binding cookie and forwards to the
    provider's consent page. The provider URL itself is never handed to the dashboard."""
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    state_secret = _require_state_secret(settings)
    initiator = _initiator(principal)
    if provider not in ready_providers(db, tenant_id, settings):
        raise ConnectorOAuthError("connector_not_ready")
    config = ready_connectors(settings, redirect_uri_for(settings, provider)).get(provider)
    if config is None:
        raise ConnectorOAuthError("connector_not_ready")
    nonce = secrets.token_urlsafe(24)
    try:
        url, verifier = build_authorization(config, tenant_id, state_secret, nonce=nonce)
    except ValueError as exc:
        raise ConnectorOAuthError("redirect_must_be_https") from exc

    begin = sign_state(state_secret, {
        "purpose": "begin", "tenant_id": tenant_id, "provider": provider,
        "nonce": nonce, "issued_at": int(_now().timestamp()),
    })
    account = get_account(db, tenant_id, provider)
    if account is None:
        # Placeholder row until a verified connection replaces it. Tokens stay empty.
        account = ConnectorAccount(
            id=str(uuid4()), tenant_id=tenant_id, provider=provider, status="pending",
            scopes=[], encrypted_tokens=encrypt_tokens({}),
        )
        db.add(account)
    # A new start replaces any earlier unfinished transaction for this provider.
    _save_txn(account, {
        "code_verifier": verifier, "nonce": nonce, "provider_url": url,
        "begin_hash": _hash(begin), "begin_used": False, "binding_hash": "",
        "initiator": initiator, "redirect_uri": config.redirect_uri,
    })
    account.pending_started_at = _now()
    db.commit()
    base = settings.cfi_public_base_url.rstrip("/")
    return f"{base}/api/v1/connectors/{provider}/begin?txn={begin}"


def begin_authorization(db: Session, *, provider: str, txn: str, settings) -> tuple[str, str]:
    """Redeem the one-time begin link. Returns (provider_url, browser_binding_secret)."""
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    state_secret = _require_state_secret(settings)
    try:
        tenant_id = peek_state_tenant(txn)
        payload = verify_state(state_secret, txn, tenant_id, provider)
    except ValueError as exc:
        raise ConnectorOAuthError("invalid_begin_link") from exc
    if payload.get("purpose") != "begin":
        raise ConnectorOAuthError("invalid_begin_link")
    account = get_account(db, tenant_id, provider)
    record = _load_txn(account)
    if record is None:
        raise ConnectorOAuthError("no_pending_authorization")
    if (record.get("begin_used") or not hmac.compare_digest(record.get("begin_hash", ""), _hash(txn))
            or record.get("nonce") != payload.get("nonce")):
        raise ConnectorOAuthError("invalid_begin_link")
    if _expired(account, BEGIN_TTL_SECONDS):
        _save_txn(account, None)
        db.commit()
        raise ConnectorOAuthError("authorization_expired")
    binding = secrets.token_urlsafe(32)
    record["begin_used"] = True
    record["binding_hash"] = _hash(binding)
    provider_url = record.pop("provider_url")
    _save_txn(account, record)
    db.commit()
    return provider_url, binding


def cancel_authorization(db: Session, *, provider: str, state: str | None, settings) -> None:
    """The owner declined at the provider. Clear the transaction if the state is genuine."""
    if provider not in CONNECTOR_SPECS or not state or not settings.cfi_oauth_state_secret:
        return
    try:
        tenant_id = peek_state_tenant(state)
        payload = verify_state(settings.cfi_oauth_state_secret, state, tenant_id, provider)
    except ValueError:
        return
    account = get_account(db, tenant_id, provider)
    record = _load_txn(account)
    if record is not None and record.get("nonce") == payload.get("nonce"):
        _save_txn(account, None)
        record_audit_event(db, tenant_id, "connector.authorization_declined", "connector_account",
                           provider, {})
        db.commit()


def complete_authorization(db: Session, *, provider: str, code: str, state: str, settings,
                           browser_binding: str | None = None, exchange=None) -> dict:
    """Verify state, transaction, initiator and browser; exchange the code; check the granted
    scopes; record the connection. Returns a short result."""
    exchange = exchange or exchange_code
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    state_secret = _require_state_secret(settings)
    try:
        tenant_id = peek_state_tenant(state)
        payload = verify_state(state_secret, state, tenant_id, provider)
    except ValueError as exc:
        raise ConnectorOAuthError("invalid_state") from exc

    account = get_account(db, tenant_id, provider)
    record = _load_txn(account)
    if record is None:
        raise ConnectorOAuthError("no_pending_authorization")
    if record.get("nonce") != payload.get("nonce"):
        # A state from an older or foreign transaction. Leave the current one untouched.
        raise ConnectorOAuthError("invalid_state")
    # One use only: clear before any further check so a replayed callback cannot reuse it.
    _save_txn(account, None)
    db.commit()

    # Expiry: verify_state already refused a state older than its TTL (oauth_flow).
    if not browser_binding or not record.get("binding_hash") or not hmac.compare_digest(
            record["binding_hash"], _hash(browser_binding)):
        record_audit_event(db, tenant_id, "connector.authorization_rejected", "connector_account",
                           provider, {"reason": "browser_mismatch"})
        db.commit()
        raise ConnectorOAuthError("browser_mismatch")
    if not _initiator_still_valid(db, tenant_id, record.get("initiator") or {}):
        record_audit_event(db, tenant_id, "connector.authorization_rejected", "connector_account",
                           provider, {"reason": "initiator_not_valid"})
        db.commit()
        raise ConnectorOAuthError("initiator_not_valid")
    if record.get("redirect_uri") != redirect_uri_for(settings, provider):
        raise ConnectorOAuthError("redirect_uri_changed")

    if provider not in ready_providers(db, tenant_id, settings):
        raise ConnectorOAuthError("connector_not_ready")
    secret = client_secret(db, tenant_id, provider, settings)
    if not secret:
        raise ConnectorOAuthError("client_secret_missing")
    spec = CONNECTOR_SPECS[provider]
    client_id = getattr(settings, spec.client_id_setting)
    try:
        tokens = exchange(
            provider, code=code, code_verifier=record["code_verifier"],
            redirect_uri=record["redirect_uri"], client_id=client_id, client_secret=secret,
        )
    except TokenExchangeError as exc:
        account.last_error_code = str(exc)[:60]
        db.commit()
        raise ConnectorOAuthError(str(exc)[:60]) from exc
    except ValueError as exc:
        raise ConnectorOAuthError(str(exc)[:60]) from exc

    granted = tokens.pop("granted_scopes", None)
    missing = [scope for scope in spec.scopes if granted is None or scope not in granted]
    if missing:
        # Granular consent: the owner unticked a permission, or the provider did not say.
        # Do not keep a grant CFI cannot use; ask the provider to revoke it.
        revoke_token(provider, tokens.get("refresh_token") or tokens.get("access_token", ""))
        account.last_error_code = "scope_not_granted" if granted is not None else "scope_not_confirmed"
        record_audit_event(db, tenant_id, "connector.authorization_rejected", "connector_account",
                           provider, {"reason": account.last_error_code})
        db.commit()
        raise ConnectorOAuthError(account.last_error_code)

    record_verified_connection(
        db, tenant_id=tenant_id, provider=provider, scopes=list(spec.scopes), tokens=tokens,
        enabled_keys=ready_providers(db, tenant_id, settings), verified=True,
    )
    record_audit_event(db, tenant_id, "connector.connected", "connector_account", provider,
                       {"scope_count": len(spec.scopes)})
    db.commit()
    return {"provider": provider, "status": "connected"}


def disconnect(db: Session, *, tenant_id: str, provider: str, revoke=None) -> dict:
    """Revoke the grant at the provider where supported, then erase every credential, the
    pending transaction, location choices and collection consent. Local erasure happens even
    if the provider call fails; the result says which, so the owner can remove access there."""
    revoke = revoke or revoke_token
    if provider not in CONNECTOR_SPECS:
        raise ConnectorOAuthError("unknown_connector")
    account = get_account(db, tenant_id, provider)
    if account is None:
        raise ConnectorOAuthError("connector_not_found")
    provider_result = "nothing_to_revoke"
    try:
        tokens = decrypt_tokens(account.encrypted_tokens) if account.encrypted_tokens else {}
    except Exception:  # undecryptable tokens are erased below either way
        tokens = {}
    token = tokens.get("refresh_token") or tokens.get("access_token")
    if token:
        provider_result = revoke(provider, token)
    account.status = "revoked"
    account.revoked_at = _now()
    account.encrypted_tokens = encrypt_tokens({})
    account.scopes = []
    _save_txn(account, None)
    try:
        update_settings(db, tenant_id=tenant_id, provider=provider, changes={},
                        remove=GRANT_BOUND_SETTINGS)
    except ValueError:
        pass  # no settings row: nothing to erase
    record_audit_event(db, tenant_id, "connector.disconnected", "connector_account", provider,
                       {"provider_revocation": provider_result})
    db.commit()
    return {"provider": provider, "status": "revoked", "provider_revocation": provider_result}
