import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Feedback


def sign(secret, timestamp, body):
    payload = str(timestamp).encode() + b"." + body
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def test_signed_webhook_ingests_events_and_deduplicates_retries(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("cfi.api.routes.webhooks.SessionLocal", factory)
    monkeypatch.setattr(
        "cfi.api.routes.webhooks.get_settings",
        lambda: Settings(cfi_webhook_secrets="webhook-tenant=webhook-secret"),
    )

    body = json.dumps({
        "events": [{"external_id": "pos-event-1", "rating": 5, "text": "Great coffee"}]
    }).encode()
    timestamp = int(time.time())
    headers = {
        "X-CFI-Timestamp": str(timestamp),
        "X-CFI-Signature": sign("webhook-secret", timestamp, body),
        "Content-Type": "application/json",
    }
    try:
        with TestClient(app) as client:
            first = client.post("/api/v1/webhooks/webhook-tenant/pos", content=body, headers=headers)
            retry = client.post("/api/v1/webhooks/webhook-tenant/pos", content=body, headers=headers)
            assert first.status_code == 202
            assert first.json()["records_collected"] == 1
            assert retry.status_code == 202
            assert retry.json()["records_duplicate"] == 1

        check = factory()
        assert check.query(Feedback).filter_by(tenant_id="webhook-tenant").count() == 1
        check.close()
    finally:
        engine.dispose()


def test_webhook_rejects_invalid_signature_and_stale_timestamp(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("cfi.api.routes.webhooks.SessionLocal", factory)
    monkeypatch.setattr(
        "cfi.api.routes.webhooks.get_settings",
        lambda: Settings(cfi_webhook_secrets="webhook-tenant=webhook-secret"),
    )
    body = b'{"events":[]}'
    try:
        with TestClient(app) as client:
            invalid = client.post(
                "/api/v1/webhooks/webhook-tenant/pos",
                content=body,
                headers={"X-CFI-Timestamp": str(int(time.time())), "X-CFI-Signature": "bad"},
            )
            assert invalid.status_code == 401

            stale_timestamp = int(time.time()) - 1000
            stale = client.post(
                "/api/v1/webhooks/webhook-tenant/pos",
                content=body,
                headers={
                    "X-CFI-Timestamp": str(stale_timestamp),
                    "X-CFI-Signature": sign("webhook-secret", stale_timestamp, body),
                },
            )
            assert stale.status_code == 401
    finally:
        engine.dispose()


def test_webhook_requires_stable_event_id(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("cfi.api.routes.webhooks.SessionLocal", factory)
    monkeypatch.setattr(
        "cfi.api.routes.webhooks.get_settings",
        lambda: Settings(cfi_webhook_secrets="webhook-tenant=webhook-secret"),
    )
    body = json.dumps({"events": [{"rating": 5, "text": "No event ID"}]}).encode()
    timestamp = int(time.time())
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/webhooks/webhook-tenant/pos",
                content=body,
                headers={
                    "X-CFI-Timestamp": str(timestamp),
                    "X-CFI-Signature": sign("webhook-secret", timestamp, body),
                },
            )
            assert response.status_code == 422
            assert "external_id" in response.json()["detail"]
    finally:
        engine.dispose()
