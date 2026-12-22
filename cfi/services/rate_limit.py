"""Atomic, privacy-preserving rate limiting for public feedback endpoints."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from fastapi import HTTPException

from cfi.core.config import get_settings
from cfi.db.models import PublicRateLimit


def enforce_public_rate_limit(db: Session, tenant_id: str, scope: str, limit: int) -> None:
    count = consume_public_rate_limit(
        db, tenant_id, scope, "tenant-wide", limit=limit, window_seconds=60
    )
    if count > limit:
        retry_after = 60 - (int(time.time()) % 60)
        raise HTTPException(
            status_code=429,
            detail="Tenant API request limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )


def consume_public_rate_limit(
    db: Session,
    tenant_id: str,
    scope: str,
    client_ip: str,
    limit: int = 5,
    window_seconds: int = 60,
) -> int:
    settings = get_settings()
    secret = settings.cfi_rate_limit_secret
    if not secret:
        if settings.app_env != "development":
            raise RuntimeError("CFI_RATE_LIMIT_SECRET must be configured outside development")
        secret = "cfi-development-rate-limit-only"

    digest = hmac.new(
        secret.encode(),
        json.dumps([tenant_id, scope, client_ip], separators=(",", ":")).encode(),
        hashlib.sha256,
    ).hexdigest()
    now_epoch = int(time.time())
    window_epoch = now_epoch - (now_epoch % window_seconds)
    window_start = datetime.fromtimestamp(window_epoch, timezone.utc)
    now = datetime.now(timezone.utc)

    table = PublicRateLimit.__table__
    # Expire pseudonymous buckets after 24 hours to bound storage and retention.
    db.execute(delete(table).where(table.c.updated_at < now - timedelta(days=1)))
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        statement = postgres_insert(table)
    elif dialect == "sqlite":
        statement = sqlite_insert(table)
    else:
        raise RuntimeError("Public rate limiting is unsupported for this database dialect")

    statement = statement.values(
        bucket_key=digest,
        tenant_id=tenant_id,
        window_start=window_start,
        request_count=1,
        updated_at=now,
    ).on_conflict_do_update(
        index_elements=[table.c.bucket_key],
        set_={
            "window_start": window_start,
            "request_count": case(
                (table.c.window_start == window_start, table.c.request_count + 1),
                else_=1,
            ),
            "updated_at": now,
        },
    ).returning(table.c.request_count)

    count = db.execute(statement).scalar_one()
    db.commit()
    return int(count)
