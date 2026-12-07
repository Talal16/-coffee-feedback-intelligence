"""Run a connected source: fetch with its stored token, ingest the records, record the outcome.

Only a source in state "connected" can sync. Tokens are decrypted here, passed to the
adapter's fetch function, and never logged or returned. Ingestion reuses the same
collection path as webhooks and imports, so deduplication by external_id applies.
"""
from collections.abc import Callable

from sqlalchemy.orm import Session

from cfi.services.collection import collect_feedback_batch
from cfi.services.connector_platform import get_account, record_sync_result
from cfi.services.connector_tokens import decrypt_tokens

MAX_ERROR_CODE_LENGTH = 60


def _source_label(provider: str) -> str:
    return f"connector:{provider}"[:80]


def sync_connected_source(
    db: Session,
    *,
    tenant_id: str,
    provider: str,
    fetch: Callable[[str], list[dict]],
) -> dict:
    account = get_account(db, tenant_id, provider)
    if account is None or account.status not in ("connected", "failed"):
        raise ValueError("connector_not_connected")

    access_token = decrypt_tokens(account.encrypted_tokens).get("access_token")
    if not access_token:
        raise ValueError("connector_token_missing")

    try:
        records = fetch(access_token)
    except Exception as exc:  # adapters raise short codes; never echo their messages
        code = type(exc).__name__.lower()[:MAX_ERROR_CODE_LENGTH]
        record_sync_result(db, tenant_id=tenant_id, provider=provider, ok=False, error_code=code)
        return {"status": "failed", "error_code": code}

    run, accepted, failed = collect_feedback_batch(
        db,
        tenant_id,
        _source_label(provider),
        records,
        permissions_verified=True,
    )
    record_sync_result(db, tenant_id=tenant_id, provider=provider, ok=True)
    return {
        "status": "ok",
        "run_id": run.id,
        "records_received": len(records),
        "records_collected": accepted,
        "records_failed": failed,
        "records_duplicate": run.manifest.get("records_duplicate", 0),
    }
