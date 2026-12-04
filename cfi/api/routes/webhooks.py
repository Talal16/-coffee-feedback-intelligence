"""Signed inbound webhooks for tenant-authorized source integrations."""
import hashlib
import hmac
import json
import time

from fastapi import APIRouter, HTTPException, Path, Request
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.session import SessionLocal
from cfi.services.collection import collect_feedback_batch
from cfi.services.rate_limit import enforce_public_rate_limit

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
MAX_WEBHOOK_BYTES = 1 * 1024 * 1024
MAX_WEBHOOK_EVENTS = 5000
MAX_CLOCK_SKEW_SECONDS = 300


def _tenant_webhook_secret(tenant_id: str) -> str | None:
    for entry in get_settings().cfi_webhook_secrets.split(","):
        if "=" not in entry:
            continue
        configured_tenant, secret = entry.strip().split("=", 1)
        if configured_tenant == tenant_id and secret:
            return secret
    return None


@router.post("/{tenant_id}/{source}", status_code=202)
async def receive_webhook(
    request: Request,
    tenant_id: str = Path(min_length=1, max_length=64),
    source: str = Path(min_length=1, max_length=40, pattern="^[a-z0-9_-]+$"),
):
    secret = _tenant_webhook_secret(tenant_id)
    if secret is None:
        raise HTTPException(status_code=404, detail="Webhook endpoint is not configured")

    timestamp_header = request.headers.get("x-cfi-timestamp", "")
    signature_header = request.headers.get("x-cfi-signature", "")
    try:
        timestamp = int(timestamp_header)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid webhook signature") from exc
    if abs(int(time.time()) - timestamp) > MAX_CLOCK_SKEW_SECONDS:
        raise HTTPException(status_code=401, detail="Webhook timestamp is outside the allowed window")

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload exceeds the 1 MB limit")

    signed_payload = str(timestamp).encode() + b"." + bytes(body)
    expected = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
    supplied = signature_header.removeprefix("sha256=")
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Webhook body must be valid JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        raise HTTPException(status_code=422, detail="Webhook body must contain an events array")
    events = payload["events"]
    if len(events) > MAX_WEBHOOK_EVENTS:
        raise HTTPException(status_code=413, detail="Webhook exceeds the 5,000-event limit")
    if any(not isinstance(event, dict) for event in events):
        raise HTTPException(status_code=422, detail="Every webhook event must be an object")
    if any(
        not isinstance(event.get("external_id"), str) or not event["external_id"].strip()
        for event in events
    ):
        raise HTTPException(
            status_code=422,
            detail="Every webhook event must include a stable external_id for replay-safe delivery",
        )

    db: Session = SessionLocal()
    try:
        enforce_public_rate_limit(
            db, tenant_id, f"inbound-webhook:{source}", get_settings().cfi_api_rate_limit_per_minute
        )
        run, accepted, failed = collect_feedback_batch(
            db,
            tenant_id,
            f"webhook:{source}",
            events,
            permissions_verified=True,
        )
        return {
            "run_id": run.id,
            "status": run.status,
            "records_received": len(events),
            "records_collected": accepted,
            "records_failed": failed,
            "records_duplicate": run.manifest.get("records_duplicate", 0),
        }
    finally:
        db.close()
