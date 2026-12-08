"""Collection stage: accepts authorized records and preserves raw source data.

This service intentionally has no analysis/model dependency. It is a batch-ingestion
boundary: malformed records are reported by row and do not silently become insights.
"""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.db.models import CollectionRun, Feedback, Tenant


def ensure_tenant(db: Session, tenant_id: str) -> None:
    """Create the tenant row if missing. Safe under concurrent first requests.

    Two requests for a new tenant can both see no row and both insert. The loser
    gets an IntegrityError; it is caught inside a savepoint so the outer transaction
    survives, and the row created by the winner is then used.
    """
    if db.get(Tenant, tenant_id) is not None:
        return
    try:
        with db.begin_nested():
            db.add(Tenant(id=tenant_id, name=tenant_id))
            db.flush()
    except IntegrityError:
        if db.get(Tenant, tenant_id) is None:
            raise


def collect_feedback_batch(
    db: Session,
    tenant_id: str,
    source: str,
    records: list[dict],
    permissions_verified: bool,
) -> tuple[CollectionRun, int, int]:
    if not permissions_verified:
        raise PermissionError("Connector permissions must be verified before collection")
    if not source or len(source) > 80:
        raise ValueError("source_invalid")
    if len(records) > 10000:
        raise ValueError("batch_limit_exceeded")

    ensure_tenant(db, tenant_id)
    run_id = str(uuid4())
    accepted = 0
    failed = 0
    duplicates = 0
    failure_details = []

    try:
        for row_index, item in enumerate(records, start=1):
            try:
                if not isinstance(item, dict):
                    raise TypeError("record_must_be_object")
                raw = dict(item)
                rating = raw.get("rating")
                if rating is not None:
                    if isinstance(rating, bool):
                        raise TypeError("rating_must_be_integer")
                    rating = int(rating)
                    if not 1 <= rating <= 5:
                        raise ValueError("rating_out_of_range")
                text = raw.get("text", "")
                if not isinstance(text, str):
                    raise TypeError("text_must_be_string")
                if len(text) > 10000:
                    raise ValueError("text_too_long")

                external_id = raw.get("external_id")
                if external_id is not None:
                    if not isinstance(external_id, str) or not external_id.strip():
                        raise ValueError("external_id_invalid")
                    if len(external_id) > 200:
                        raise ValueError("external_id_invalid")
                    existing = db.query(Feedback.id).filter_by(
                        tenant_id=tenant_id, source=source, external_id=external_id
                    ).first()
                    if existing:
                        duplicates += 1
                        continue

                for field_name, max_length in (
                    ("branch_id", 100), ("product_id", 100), ("customer_ref", 160)
                ):
                    value = raw.get(field_name)
                    if value is not None and (
                        not isinstance(value, str) or len(value) > max_length
                    ):
                        raise ValueError(f"{field_name}_invalid")

                occurred = raw.get("occurred_at")
                if isinstance(occurred, str):
                    occurred = datetime.fromisoformat(occurred.replace("Z", "+00:00"))
                if occurred is not None and not isinstance(occurred, datetime):
                    raise TypeError("occurred_at_invalid")
                if occurred is not None and occurred.tzinfo is None:
                    occurred = occurred.replace(tzinfo=timezone.utc)

                fingerprint_payload = {"source": source, "external_id": external_id, "raw": raw}
                if not external_id:
                    # Similar anonymous comments can be distinct customers; do not collapse them.
                    fingerprint_payload["ingest_nonce"] = str(uuid4())
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, default=str).encode()
                ).hexdigest()

                try:
                    # Savepoints let a concurrent duplicate fail without rolling back
                    # unrelated valid records in the same import batch.
                    with db.begin_nested():
                        db.add(Feedback(
                            id=str(uuid4()),
                            tenant_id=tenant_id,
                            source=source,
                            external_id=external_id,
                            rating=rating,
                            text=text,
                            branch_id=raw.get("branch_id"),
                            product_id=raw.get("product_id"),
                            customer_ref=raw.get("customer_ref"),
                            occurred_at=occurred or datetime.now(timezone.utc),
                            raw_payload=raw,
                            content_hash=fingerprint,
                            quality_status="pending",
                        ))
                        db.flush()
                    accepted += 1
                except IntegrityError:
                    duplicates += 1
            except (ValueError, TypeError, KeyError) as exc:
                failed += 1
                failure_details.append({"row": row_index, "reason": type(exc).__name__})

        run = CollectionRun(
            id=run_id,
            tenant_id=tenant_id,
            source_id=source,
            connector_type="batch",
            status="completed" if failed == 0 else "partial",
            collected=accepted,
            failed=failed,
            permissions_verified=True,
            metadata_preserved=True,
            manifest={
                "records_received": len(records),
                "records_collected": accepted,
                "records_failed": failed,
                "records_duplicate": duplicates,
                "analysis_status": "pending",
                "raw_metadata_preserved": True,
                "failure_details": failure_details,
            },
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run, accepted, failed
    except Exception:
        db.rollback()
        raise
