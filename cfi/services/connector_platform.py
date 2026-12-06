"""Provider-neutral connector state. Only verified outcomes are recorded as connected.

A source starts "pending". It becomes "connected" only through record_verified_connection,
which requires the connector to be enabled for this deployment and the tokens to be stored
encrypted. Failures and revocations are recorded explicitly. No provider code lives here.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import ConnectorAccount
from cfi.services.connector_tokens import encrypt_tokens

STATUSES = ("pending", "connected", "failed", "revoked")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_account(db: Session, tenant_id: str, provider: str) -> ConnectorAccount | None:
    return (
        db.query(ConnectorAccount)
        .filter_by(tenant_id=tenant_id, provider=provider)
        .one_or_none()
    )


def record_verified_connection(
    db: Session,
    *,
    tenant_id: str,
    provider: str,
    scopes: list[str],
    tokens: dict,
    enabled_keys: set[str],
    verified: bool,
) -> ConnectorAccount:
    """Mark a source connected. Refuses unless the deployment enables it and the
    connection was verified against the provider."""
    if provider not in enabled_keys:
        raise PermissionError("connector_not_enabled_for_deployment")
    if not verified:
        raise ValueError("connection_not_verified")
    account = get_account(db, tenant_id, provider)
    if account is None:
        account = ConnectorAccount(
            id=str(uuid4()), tenant_id=tenant_id, provider=provider
        )
        db.add(account)
    account.status = "connected"
    account.scopes = list(scopes)
    account.encrypted_tokens = encrypt_tokens(tokens)
    account.connected_at = _now()
    account.revoked_at = None
    account.last_error_code = None
    db.commit()
    return account


def record_sync_result(
    db: Session, *, tenant_id: str, provider: str, ok: bool, error_code: str | None = None
) -> ConnectorAccount:
    account = get_account(db, tenant_id, provider)
    if account is None or account.status not in ("connected", "failed"):
        raise ValueError("connector_not_connected")
    account.last_sync_at = _now()
    if ok:
        account.status = "connected"  # a failed source that syncs again is connected
        account.last_error_code = None
    else:
        account.status = "failed"
        account.last_error_code = (error_code or "sync_failed")[:60]
    db.commit()
    return account


def revoke(db: Session, *, tenant_id: str, provider: str) -> ConnectorAccount:
    account = get_account(db, tenant_id, provider)
    if account is None:
        raise ValueError("connector_not_found")
    account.status = "revoked"
    account.revoked_at = _now()
    account.encrypted_tokens = encrypt_tokens({})  # drop stored tokens
    db.commit()
    return account
