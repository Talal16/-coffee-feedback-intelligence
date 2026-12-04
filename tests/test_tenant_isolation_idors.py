"""Cross-tenant IDOR regression tests for tenant-owned resource identifiers.

These tests exercise API boundaries with two independent tenant principals against
the same database. A foreign resource identifier must be indistinguishable from a
missing resource and must not mutate the owning tenant's record.
"""
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import (
    APIKey,
    AuditEvent,
    Customer,
    Issue,
    QRTarget,
    Tenant,
    WebhookDelivery,
    WebhookEndpoint,
)
from cfi.db.session import get_db


def test_foreign_resource_ids_cannot_read_or_mutate_tenant_records():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([
        Tenant(id="isolation-a", name="Tenant A"),
        Tenant(id="isolation-b", name="Tenant B"),
    ])
    db.flush()

    issue = Issue(
        id="issue-owned-by-a",
        tenant_id="isolation-a",
        title="A-only issue",
        status="open",
        priority="medium",
        evidence_ids=[],
    )
    customer = Customer(
        id="customer-owned-by-a",
        tenant_id="isolation-a",
        external_ref="customer-a",
        consent_status="unknown",
    )
    qr_target = QRTarget(
        id="qr-owned-by-a",
        token="a" * 64,
        tenant_id="isolation-a",
        label="Tenant A QR",
    )
    endpoint = WebhookEndpoint(
        id="endpoint-owned-by-a",
        tenant_id="isolation-a",
        url="https://hooks.example.com/cfi",
        event_types=["order.created"],
        active=True,
    )
    delivery = WebhookDelivery(
        id="delivery-owned-by-a",
        tenant_id="isolation-a",
        endpoint_id=endpoint.id,
        event_id="event-a",
        event_type="order.created",
        payload={"type": "order.created"},
        status="failed",
        attempts=1,
        max_attempts=8,
        available_at=datetime.now(timezone.utc),
    )
    api_key = APIKey(
        id="key-owned-by-a",
        tenant_id="isolation-a",
        name="Tenant A integration",
        key_prefix="cfi_tenant_a",
        key_hash="a" * 64,
        role="analyst",
    )
    db.add_all([issue, customer, qr_target, endpoint, delivery, api_key])
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("isolation-b")
    try:
        with TestClient(app) as client:
            # Resource-level IDOR checks: tenant B cannot mutate tenant A's objects.
            assert client.patch(
                f"/api/v1/issues/{issue.id}", json={"status": "resolved"}
            ).status_code == 404
            assert client.patch(
                f"/api/v1/customers/{customer.id}/consent",
                json={"consent_status": "granted"},
            ).status_code == 404
            assert client.get(
                f"/api/v1/qr/targets/{qr_target.id}/image"
            ).status_code == 404
            assert client.get(
                f"/api/v1/webhooks/endpoints/{endpoint.id}/deliveries"
            ).status_code == 404
            assert client.post(
                f"/api/v1/webhooks/deliveries/{delivery.id}/retry"
            ).status_code == 404
            assert client.delete(f"/api/v1/api-keys/{api_key.id}").status_code == 404

            # The foreign resources remain unchanged after all denied requests.
            db.refresh(issue)
            db.refresh(customer)
            db.refresh(delivery)
            db.refresh(api_key)
            assert issue.status == "open"
            assert customer.consent_status == "unknown"
            assert delivery.status == "failed"
            assert delivery.attempts == 1
            assert api_key.revoked_at is None
            assert db.query(AuditEvent).filter_by(
                tenant_id="isolation-a", entity_id=issue.id, action="issue.updated"
            ).count() == 0

            # The owning tenant can still access its own records.
            app.dependency_overrides[get_tenant_principal] = (
                lambda: TenantPrincipal("isolation-a")
            )
            assert client.patch(
                f"/api/v1/issues/{issue.id}", json={"status": "resolved"}
            ).status_code == 200
            assert client.patch(
                f"/api/v1/customers/{customer.id}/consent",
                json={"consent_status": "granted"},
            ).status_code == 200
            assert client.get(
                f"/api/v1/webhooks/endpoints/{endpoint.id}/deliveries"
            ).status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
