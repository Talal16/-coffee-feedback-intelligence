"""Per-tenant connector configuration read from and written to the database.

Each owner (tenant) enables connectors and sets their own client id and settings. The
client secret is stored encrypted, never returned by any read function, and never logged.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import ConnectorConfig
from cfi.services.connector_registry import CONNECTOR_SPECS
from cfi.services.connector_tokens import decrypt_tokens, encrypt_tokens

MAX_SETTINGS_KEYS = 20


def _row(db: Session, tenant_id: str, provider: str) -> ConnectorConfig | None:
    return db.query(ConnectorConfig).filter_by(tenant_id=tenant_id, provider=provider).one_or_none()


def set_config(db: Session, *, tenant_id: str, provider: str, enabled: bool, client_id: str,
               client_secret: str | None = None, settings: dict | None = None) -> None:
    if provider not in CONNECTOR_SPECS:
        raise ValueError("unknown_provider")
    if settings is not None and len(settings) > MAX_SETTINGS_KEYS:
        raise ValueError("too_many_settings")
    row = _row(db, tenant_id, provider)
    if row is None:
        row = ConnectorConfig(id=str(uuid4()), tenant_id=tenant_id, provider=provider)
        db.add(row)
    row.enabled = enabled
    row.client_id = client_id.strip()
    if client_secret is not None:
        row.encrypted_client_secret = encrypt_tokens({"client_secret": client_secret})
    row.settings_json = dict(settings or {})
    row.updated_at = datetime.now(timezone.utc)
    db.commit()


def public_view(db: Session, tenant_id: str, provider: str) -> dict:
    """Safe view: never includes the client secret."""
    row = _row(db, tenant_id, provider)
    if row is None:
        return {"provider": provider, "enabled": False, "client_id_set": False, "settings": {}}
    return {
        "provider": provider,
        "enabled": row.enabled,
        "client_id_set": bool(row.client_id),
        "secret_set": row.encrypted_client_secret is not None,
        "settings": dict(row.settings_json or {}),
    }


def ready_providers(db: Session, tenant_id: str) -> set[str]:
    """Providers this tenant may use right now: enabled, client id set, and a secret stored."""
    ready = set()
    for row in db.query(ConnectorConfig).filter_by(tenant_id=tenant_id, enabled=True).all():
        if row.client_id and row.encrypted_client_secret:
            ready.add(row.provider)
    return ready


def client_secret(db: Session, tenant_id: str, provider: str) -> str | None:
    """Internal use only, for the token exchange. Never return this to an API caller."""
    row = _row(db, tenant_id, provider)
    if row is None or row.encrypted_client_secret is None:
        return None
    return decrypt_tokens(row.encrypted_client_secret).get("client_secret")
