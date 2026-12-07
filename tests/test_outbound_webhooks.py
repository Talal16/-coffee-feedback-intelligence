import hashlib
import hmac
import json
import socket
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant, WebhookDelivery, WebhookEndpoint
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.outbound_webhooks import (
    LEASE_SECONDS,
    ResolvedDestination,
    claim_delivery,
    deliver_one,
    resolve_destination,
    signing_secret,
    _record_failure,
    _record_success,
)


def make_client(monkeypatch):
    settings = Settings(
        app_env="development",
        cfi_outbound_webhook_master_key="test-outbound-master-key-0123456789abcdef",
        cfi_rate_limit_secret="test-rate-limit-secret",
    )
    monkeypatch.setattr("cfi.api.routes.outbound_webhooks.get_settings", lambda: settings)
    monkeypatch.setattr("cfi.services.outbound_webhooks.get_settings", lambda: settings)
    monkeypatch.setattr(
        "cfi.api.routes.outbound_webhooks.validate_destination", lambda _url: None
    )
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id="hooks-a", name="Hooks A"), Tenant(id="hooks-b", name="Hooks B")])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("hooks-a")
    return TestClient(app), db, engine


def test_endpoint_management_returns_secret_once_and_is_tenant_scoped(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        created = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi",
            "event_types": ["order.created"],
        })
        assert created.status_code == 201
        body = created.json()
        assert body["signing_secret"] == signing_secret(body["id"], "hooks-a")
        assert "signing_secret" not in client.get("/api/v1/webhooks/endpoints").json()[0]
        assert client.get(f"/api/v1/webhooks/endpoints/{body['id']}/deliveries").status_code == 200

        app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("hooks-b")
        assert client.get("/api/v1/webhooks/endpoints").json() == []
        assert client.delete(f"/api/v1/webhooks/endpoints/{body['id']}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_audit_action_enqueues_and_worker_sends_signed_delivery(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        response = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi",
            "event_types": ["order.created"],
        })
        assert response.status_code == 201
        endpoint_id = response.json()["id"]
        record_audit_event(
            db, "hooks-a", "order.created", "order", "order-123",
            {"total_amount": "42.00", "currency": "EGP"},
        )
        db.commit()
        delivery = db.query(WebhookDelivery).one()
        assert delivery.status == "pending"

        sent = {}

        class FakeClient:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def send(self, request):
                sent.update(
                    url=str(request.url),
                    content=request.content,
                    headers=request.headers,
                    extensions=request.extensions,
                )
                return Mock(status_code=204)

        monkeypatch.setattr("cfi.services.outbound_webhooks.httpx.Client", FakeClient)
        monkeypatch.setattr(
            "cfi.services.outbound_webhooks.resolve_destination",
            lambda _url: ResolvedDestination(
                host="hooks.example.com",
                address="93.184.216.34",
                pinned_url="https://93.184.216.34/cfi",
            ),
        )
        assert deliver_one(db, "test-worker") is True
        db.refresh(delivery)
        assert delivery.status == "succeeded"
        assert delivery.attempts == 1
        assert sent["url"] == "https://93.184.216.34/cfi"
        assert sent["headers"]["Host"] == "hooks.example.com"
        assert sent["extensions"]["sni_hostname"] == "hooks.example.com"
        timestamp = sent["headers"]["X-CFI-Timestamp"]
        secret = signing_secret(endpoint_id, "hooks-a")
        expected = hmac.new(
            secret.encode(), timestamp.encode() + b"." + sent["content"], hashlib.sha256
        ).hexdigest()
        assert sent["headers"]["X-CFI-Signature"] == f"sha256={expected}"
        payload = json.loads(sent["content"])
        assert payload["type"] == "order.created"
        assert payload["data"]["entity_id"] == "order-123"
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_failed_delivery_is_retried_with_backoff(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        response = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi", "event_types": ["*"],
        })
        assert response.status_code == 201
        record_audit_event(db, "hooks-a", "customer.created", "customer", "cust-1", {})
        db.commit()
        delivery = db.query(WebhookDelivery).one()

        class FailedClient:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def send(self, _request):
                return Mock(status_code=503)

        monkeypatch.setattr("cfi.services.outbound_webhooks.httpx.Client", FailedClient)
        monkeypatch.setattr(
            "cfi.services.outbound_webhooks.resolve_destination",
            lambda _url: ResolvedDestination(
                host="hooks.example.com",
                address="93.184.216.34",
                pinned_url="https://93.184.216.34/cfi",
            ),
        )
        before = datetime.now(timezone.utc)
        assert deliver_one(db, "test-worker") is True
        db.refresh(delivery)
        assert delivery.status == "retrying"
        assert delivery.attempts == 1
        assert delivery.last_status_code == 503
        assert delivery.available_at.replace(tzinfo=timezone.utc) > before
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_webhook_exception_message_is_not_persisted(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        endpoint = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi?token=private-value", "event_types": ["*"],
        }).json()
        record_audit_event(db, "hooks-a", "customer.created", "customer", "cust-redacted", {})
        db.commit()

        class RaisingClient:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def send(self, _request):
                raise RuntimeError("request failed for token=private-value")

        monkeypatch.setattr("cfi.services.outbound_webhooks.httpx.Client", RaisingClient)
        monkeypatch.setattr(
            "cfi.services.outbound_webhooks.resolve_destination",
            lambda _url: ResolvedDestination(
                host="hooks.example.com",
                address="93.184.216.34",
                pinned_url="https://93.184.216.34/cfi",
            ),
        )

        assert deliver_one(db, "redaction-worker") is True
        delivery = db.query(WebhookDelivery).one()
        assert delivery.status == "retrying"
        assert delivery.last_error == "RuntimeError"
        assert "private-value" not in delivery.last_error
        assert endpoint["id"] == delivery.endpoint_id
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_crashed_webhook_worker_lease_is_reclaimed(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        endpoint = WebhookEndpoint(
            id="crash-endpoint", tenant_id="hooks-a", url="https://hooks.example.com/cfi",
            event_types=["*"], active=True,
        )
        delivery = WebhookDelivery(
            id="crash-delivery", tenant_id="hooks-a", endpoint_id=endpoint.id,
            event_id="crash-event", event_type="order.created", payload={"type": "order.created"},
            status="delivering", attempts=1, max_attempts=3,
            available_at=datetime.now(timezone.utc),
            locked_at=datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS + 1),
            locked_by="crashed-worker",
        )
        db.add_all([endpoint, delivery])
        db.commit()

        recovered = claim_delivery(db, "recovery-worker")

        assert recovered is not None
        assert recovered.id == delivery.id
        assert recovered.status == "delivering"
        assert recovered.attempts == 2
        assert recovered.locked_by == "recovery-worker"
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_crashed_webhook_worker_at_attempt_limit_is_failed(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        endpoint = WebhookEndpoint(
            id="exhausted-endpoint", tenant_id="hooks-a", url="https://hooks.example.com/cfi",
            event_types=["*"], active=True,
        )
        delivery = WebhookDelivery(
            id="exhausted-delivery", tenant_id="hooks-a", endpoint_id=endpoint.id,
            event_id="exhausted-event", event_type="order.created", payload={},
            status="delivering", attempts=3, max_attempts=3,
            available_at=datetime.now(timezone.utc),
            locked_at=datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS + 1),
            locked_by="crashed-worker",
        )
        db.add_all([endpoint, delivery])
        db.commit()

        recovered = claim_delivery(db, "recovery-worker")

        assert recovered is None
        db.refresh(delivery)
        assert delivery.status == "failed"
        assert delivery.last_error == "WorkerLeaseExpired"
        assert delivery.locked_at is None
        assert delivery.locked_by is None
        assert delivery.attempts == delivery.max_attempts
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_stale_webhook_worker_cannot_finalize_a_reclaimed_delivery(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        endpoint = WebhookEndpoint(
            id="fenced-endpoint", tenant_id="hooks-a", url="https://hooks.example.com/cfi",
            event_types=["*"], active=True,
        )
        delivery = WebhookDelivery(
            id="fenced-delivery", tenant_id="hooks-a", endpoint_id=endpoint.id,
            event_id="fenced-event", event_type="order.created", payload={},
            status="delivering", attempts=2, max_attempts=3,
            available_at=datetime.now(timezone.utc),
            locked_at=datetime.now(timezone.utc), locked_by="current-worker",
        )
        db.add_all([endpoint, delivery])
        db.commit()

        assert _record_success(db, delivery.id, "stale-worker", 204) is False
        assert _record_failure(db, delivery, "stale-worker", "timeout", None) is False
        db.refresh(delivery)
        assert delivery.status == "delivering"
        assert delivery.locked_by == "current-worker"

        assert _record_success(db, delivery.id, "current-worker", 204) is True
        db.refresh(delivery)
        assert delivery.status == "succeeded"
        assert delivery.last_status_code == 204
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_private_or_non_https_webhook_destinations_are_rejected(monkeypatch):
    from fastapi import HTTPException
    from cfi.services.outbound_webhooks import validate_destination

    import pytest

    with pytest.raises(HTTPException):
        validate_destination("http://hooks.example.com")
    with pytest.raises(HTTPException):
        validate_destination("https://localhost/hook")


def test_webhook_dns_resolution_is_pinned_to_a_public_ip(monkeypatch):
    monkeypatch.setattr(
        "cfi.services.outbound_webhooks.socket.getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        ],
    )
    destination = resolve_destination("https://hooks.example.com/cfi?event=1")
    assert destination.host == "hooks.example.com"
    assert destination.address == "93.184.216.34"
    assert destination.pinned_url == "https://93.184.216.34/cfi?event=1"


def test_webhook_dns_resolution_rejects_mixed_public_and_private_answers(monkeypatch):
    import pytest
    from fastapi import HTTPException

    monkeypatch.setattr(
        "cfi.services.outbound_webhooks.socket.getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443)),
        ],
    )
    with pytest.raises(HTTPException):
        resolve_destination("https://rebind.example/hook")



def test_tenant_deletion_waits_for_active_delivery_then_removes_webhook_data(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        endpoint = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi", "event_types": ["*"],
        }).json()
        delivery = WebhookDelivery(
            id="active-delivery", tenant_id="hooks-a", endpoint_id=endpoint["id"],
            event_id="event-active", event_type="order.created", payload={},
            status="delivering", attempts=1, max_attempts=8,
            available_at=datetime.now(timezone.utc),
        )
        db.add(delivery)
        db.commit()
        blocked = client.delete("/api/v1/privacy/data?confirm=true")
        assert blocked.status_code == 409
        delivery.status = "failed"
        db.commit()
        deleted = client.delete("/api/v1/privacy/data?confirm=true")
        assert deleted.status_code == 200
        assert deleted.json()["deleted_records"]["webhook_deliveries"] == 1
        assert deleted.json()["deleted_records"]["webhook_endpoints"] == 1
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_retried_delivery_reuses_delivery_id_event_id_and_body_for_receiver_dedupe(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        response = client.post("/api/v1/webhooks/endpoints", json={
            "url": "https://hooks.example.com/cfi", "event_types": ["*"],
        })
        assert response.status_code == 201
        record_audit_event(db, "hooks-a", "customer.created", "customer", "cust-1", {})
        db.commit()
        delivery = db.query(WebhookDelivery).one()
        sent = []

        class SequenceClient:
            responses = [503, 200]

            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def send(self, request):
                sent.append(request)
                return Mock(status_code=self.responses.pop(0))

        monkeypatch.setattr("cfi.services.outbound_webhooks.httpx.Client", SequenceClient)
        monkeypatch.setattr(
            "cfi.services.outbound_webhooks.resolve_destination",
            lambda _url: ResolvedDestination(
                host="hooks.example.com",
                address="93.184.216.34",
                pinned_url="https://93.184.216.34/cfi",
            ),
        )
        assert deliver_one(db, "test-worker") is True
        db.refresh(delivery)
        assert delivery.status == "retrying"
        # Make the retry immediately claimable without waiting for backoff.
        delivery.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        assert deliver_one(db, "test-worker") is True
        db.refresh(delivery)
        assert delivery.attempts == 2
        assert delivery.status != "retrying"

        assert len(sent) == 2
        first, second = sent
        # Same delivery identifier, event type and body across attempts lets a receiver
        # deduplicate retried deliveries. Only the timestamp and signature may differ.
        assert first.headers["X-CFI-Delivery"] == second.headers["X-CFI-Delivery"] == delivery.id
        assert first.headers["X-CFI-Event"] == second.headers["X-CFI-Event"] == delivery.event_type
        assert first.content == second.content
        body = json.loads(second.content)
        assert body["id"] == delivery.event_id
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()


def test_no_store_cache_header_is_set_on_tenant_api_responses(monkeypatch):
    client, db, engine = make_client(monkeypatch)
    try:
        for path in (
            "/api/v1/webhooks/endpoints",
            "/api/v1/analysis/jobs/missing-job",
            "/api/v1/catalog/branches",
        ):
            response = client.get(path)
            assert response.headers.get("cache-control") == "no-store", path
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
        engine.dispose()
