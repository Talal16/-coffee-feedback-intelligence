"""Outbound webhook scheduling, SSRF guardrails and signed delivery worker."""
import hashlib
import hmac
import ipaddress
import json
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import WebhookDelivery, WebhookEndpoint

LEASE_SECONDS = 60
MAX_RETRY_SECONDS = 3600
SUPPORTED_EVENTS = {
    "branch.created", "branch.updated", "product.created", "product.updated",
    "issue.created", "issue.updated", "customer.created", "customer.consent_updated",
    "order.created", "ai_governance.updated", "api_key.created", "api_key.revoked",
}


@dataclass(frozen=True)
class ResolvedDestination:
    host: str
    address: str
    pinned_url: str


def resolve_destination(url: str) -> ResolvedDestination:
    """Resolve and pin an HTTPS webhook host to a validated public IP.

    The outgoing request uses the IP literal for TCP, while preserving the
    original hostname for the HTTP Host header and TLS SNI/certificate check.
    This closes the DNS-rebinding gap between validation and connection.
    """
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid webhook destination URL") from exc
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(status_code=422, detail="Webhook destination must be an HTTPS URL without credentials")
    if port not in (None, 443):
        raise HTTPException(status_code=422, detail="Webhook destination must use port 443")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost")):
        raise HTTPException(status_code=422, detail="Private network destinations are not allowed")
    try:
        resolved = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(str(ipaddress.ip_address(item[4][0])) for item in resolved))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Webhook destination host could not be safely resolved") from exc
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise HTTPException(status_code=422, detail="Webhook destination must resolve only to public IP addresses")

    address = addresses[0]
    url_host = "[" + address + "]" if ":" in address else address
    pinned_url = urlunsplit(("https", url_host, parsed.path or "/", parsed.query, ""))
    return ResolvedDestination(host=host, address=address, pinned_url=pinned_url)


def validate_destination(url: str) -> None:
    # Creation-time validation is useful feedback; delivery resolves and pins
    # again immediately before connecting.
    resolve_destination(url)

def signing_secret(endpoint_id: str, tenant_id: str) -> str:
    master = get_settings().cfi_outbound_webhook_master_key
    if not master:
        if get_settings().app_env != "development":
            raise RuntimeError("CFI_OUTBOUND_WEBHOOK_MASTER_KEY is required")
        master = "development-only-outbound-webhook-master-key"
    if len(master) < 32:
        raise RuntimeError("CFI_OUTBOUND_WEBHOOK_MASTER_KEY must contain at least 32 characters")
    return hmac.new(
        master.encode(), f"cfi-outbound:{tenant_id}:{endpoint_id}".encode(), hashlib.sha256
    ).hexdigest()


def enqueue_event(db: Session, tenant_id: str, event_type: str, data: dict) -> int:
    with db.no_autoflush:
        endpoints = db.query(WebhookEndpoint).filter_by(
            tenant_id=tenant_id, active=True
        ).all()
    created = 0
    event_id = str(uuid4())
    payload = {
        "id": event_id,
        "type": event_type,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    for endpoint in endpoints:
        if "*" not in endpoint.event_types and event_type not in endpoint.event_types:
            continue
        db.add(WebhookDelivery(
            id=str(uuid4()), tenant_id=tenant_id, endpoint_id=endpoint.id,
            event_id=event_id, event_type=event_type, payload=payload,
            status="pending", attempts=0, max_attempts=8,
            available_at=datetime.now(timezone.utc),
        ))
        created += 1
    return created


def claim_delivery(db: Session, worker_id: str) -> WebhookDelivery | None:
    now = datetime.now(timezone.utc)
    expired = (
        db.query(WebhookDelivery)
        .filter(
            WebhookDelivery.status == "delivering",
            WebhookDelivery.locked_at < now - timedelta(seconds=LEASE_SECONDS),
        )
        .with_for_update(skip_locked=True)
        .all()
    )
    for row in expired:
        row.locked_at = None
        row.locked_by = None
        if row.attempts >= row.max_attempts:
            row.status = "failed"
            row.last_error = "WorkerLeaseExpired"
        else:
            row.status = "retrying"
            row.available_at = now
    db.flush()

    query = db.query(WebhookDelivery).filter(
        WebhookDelivery.status.in_(["pending", "retrying"]),
        WebhookDelivery.available_at <= now,
    ).order_by(WebhookDelivery.available_at, WebhookDelivery.created_at)
    row = query.with_for_update(skip_locked=True).first()
    if row is None:
        db.commit()
        return None
    row.status = "delivering"
    row.locked_at = now
    row.locked_by = worker_id
    row.attempts += 1
    db.commit()
    db.refresh(row)
    return row


def _record_failure(
    db: Session,
    row: WebhookDelivery,
    worker_id: str,
    error: str,
    status_code: int | None,
) -> bool:
    values = {
        "last_error": error[:500],
        "last_status_code": status_code,
        "locked_at": None,
        "locked_by": None,
        "updated_at": datetime.now(timezone.utc),
    }
    if row.attempts >= row.max_attempts:
        values["status"] = "failed"
    else:
        values["status"] = "retrying"
        delay = min(MAX_RETRY_SECONDS, 2 ** min(row.attempts, 10))
        values["available_at"] = datetime.now(timezone.utc) + timedelta(seconds=delay)
    updated = db.query(WebhookDelivery).filter_by(
        id=row.id, status="delivering", locked_by=worker_id
    ).update(values, synchronize_session=False)
    db.commit()
    return updated == 1


def _record_success(db: Session, delivery_id: str, worker_id: str, status_code: int) -> bool:
    updated = db.query(WebhookDelivery).filter_by(
        id=delivery_id, status="delivering", locked_by=worker_id
    ).update(
        {
            "status": "succeeded",
            "last_status_code": status_code,
            "last_error": None,
            "locked_at": None,
            "locked_by": None,
            "updated_at": datetime.now(timezone.utc),
        },
        synchronize_session=False,
    )
    db.commit()
    return updated == 1


def deliver_one(db: Session, worker_id: str) -> bool:
    row = claim_delivery(db, worker_id)
    if row is None:
        return False
    endpoint = db.query(WebhookEndpoint).filter_by(
        id=row.endpoint_id, tenant_id=row.tenant_id, active=True
    ).first()
    if endpoint is None:
        _record_failure(db, row, worker_id, "endpoint_disabled_or_deleted", None)
        return True
    try:
        destination = resolve_destination(endpoint.url)
        body = json.dumps(row.payload, separators=(",", ":"), sort_keys=True).encode()
        timestamp = str(int(time.time()))
        secret = signing_secret(endpoint.id, endpoint.tenant_id)
        signature = hmac.new(
            secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        request = httpx.Request(
            "POST",
            destination.pinned_url,
            content=body,
            headers={
                "Host": destination.host,
                "Content-Type": "application/json",
                "X-CFI-Event": row.event_type,
                "X-CFI-Delivery": row.id,
                "X-CFI-Timestamp": timestamp,
                "X-CFI-Signature": f"sha256={signature}",
            },
            extensions={"sni_hostname": destination.host},
        )
        with httpx.Client(
            timeout=10.0, follow_redirects=False, trust_env=False, http2=False
        ) as client:
            response = client.send(request)
        if 200 <= response.status_code < 300:
            _record_success(db, row.id, worker_id, response.status_code)
        else:
            _record_failure(
                db, row, worker_id, f"receiver_http_{response.status_code}", response.status_code
            )
    except Exception as exc:
        db.rollback()
        current = db.query(WebhookDelivery).filter_by(
            id=row.id, status="delivering", locked_by=worker_id
        ).first()
        if current is not None:
            # Exception messages can contain the configured destination URL,
            # including sensitive query parameters. Persist only the class.
            _record_failure(db, current, worker_id, type(exc).__name__, None)
    return True
