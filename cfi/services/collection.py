"""Collection stage: accepts authorized records and preserves raw source data.
This service intentionally has no analysis/model dependency."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy.orm import Session
from cfi.db.models import CollectionRun, Feedback, Tenant


def ensure_tenant(db: Session, tenant_id: str) -> None:
    if db.get(Tenant, tenant_id) is None:
        db.add(Tenant(id=tenant_id, name=tenant_id))
        db.flush()


def collect_feedback_batch(db: Session, tenant_id: str, source: str, records: list[dict],
                           permissions_verified: bool) -> tuple[CollectionRun, int, int]:
    if not permissions_verified:
        raise PermissionError("Connector permissions must be verified before collection")
    ensure_tenant(db, tenant_id)
    run_id = str(uuid4())
    accepted = failed = 0\n    failure_details = []\n    row_index = 0
    for item in records:
        try:
            raw = dict(item)
            canonical = {
                "source": source,
                "external_id": raw.get("external_id"),
                "rating": raw.get("rating"),
                "text": raw.get("text", ""),
                "branch_id": raw.get("branch_id"),
                "product_id": raw.get("product_id"),
                "customer_ref": raw.get("customer_ref"),
                "occurred_at": raw.get("occurred_at"),
                "raw_payload": raw,
            }
            if canonical["rating"] is not None and not 1 <= int(canonical["rating"]) <= 5:
                raise ValueError("rating_out_of_range")
            if not isinstance(canonical["text"], str):
                raise ValueError("text_must_be_string")
            fingerprint_payload = {"source": source, "external_id": raw.get("external_id"), "raw": raw}\n            if not raw.get("external_id"):\n                fingerprint_payload["ingest_nonce"] = str(uuid4())\n            fingerprint = hashlib.sha256(json.dumps(fingerprint_payload, sort_keys=True, default=str).encode()).hexdigest()
            exists = db.query(Feedback).filter_by(
                tenant_id=tenant_id, source=source, content_hash=fingerprint
            ).first()
            if exists:
                continue
            occurred = canonical["occurred_at"]
            if isinstance(occurred, str):
                occurred = datetime.fromisoformat(occurred.replace("Z", "+00:00"))
            db.add(Feedback(
                id=str(uuid4()), tenant_id=tenant_id, source=source,
                external_id=canonical["external_id"], rating=canonical["rating"],
                text=canonical["text"], branch_id=canonical["branch_id"],
                product_id=canonical["product_id"], customer_ref=canonical["customer_ref"],
                occurred_at=occurred or datetime.now(timezone.utc), raw_payload=raw,
                content_hash=fingerprint, quality_status="pending",
            ))
            accepted += 1
        except Exception:
            failed += 1
    run = CollectionRun(
        id=run_id, tenant_id=tenant_id, source_id=source, connector_type="batch",
        status="completed" if failed == 0 else "partial", collected=accepted, failed=failed,
        permissions_verified=True, metadata_preserved=True,
        manifest={"records_collected": accepted, "records_failed": failed,
                  "analysis_status": "pending", "raw_metadata_preserved": True,\n                  "failure_details": failure_details},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run, accepted, failed
