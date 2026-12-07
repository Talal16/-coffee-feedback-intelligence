"""Cross-tenant tests for remaining tenant-owned routes: customers, issues, webhook deliveries,
orders list and audit list.

Tenant B must not read, change, or see tenant A's records. Foreign ids return 404 and do
not mutate the owning tenant's record. List endpoints must not include tenant A's rows.
"""

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import (
    AuditEvent,
    Customer,
    Issue,
    Order,
    Tenant,
    WebhookDelivery,
    WebhookEndpoint,
)
from cfi.db.session import get_db


def _seed(db):
    now = datetime.now(timezone.utc)
    db.add_all([
        Tenant(id="reads-a", name="Tenant A"),
        Tenant(id="reads-b", name="Tenant B"),
    ])
    db.flush()
    db.add_all([
        Customer(id="customer-owned-by-a", tenant_id="reads-a", external_ref="ext-a-cust-secret",
                 display_name="A Customer", consent_status="unknown"),
        Issue(id="issue-owned-by-a", tenant_id="reads-a", title="A issue secret",
              status="open", priority="medium", evidence_ids=[]),
        Order(id="order-owned-by-a", tenant_id="reads-a", external_id="ext-a-order-secret",
              status="completed", total_amount=100, occurred_at=now),
        WebhookEndpoint(id="endpoint-owned-by-a", tenant_id="reads-a",
                        url="https://hooks.example.com/reads-a", event_types=["order.created"],
                        active=True),
        AuditEvent(id="audit-owned-by-a", tenant_id="reads-a", action="issue.updated",
                   entity_type="issue", entity_id="issue-owned-by-a", event_metadata={}),
    ])
    db.flush()
    db.add(WebhookDelivery(
        id="delivery-owned-by-a", tenant_id="reads-a", endpoint_id="endpoint-owned-by-a",
        event_id="evt-a-1", event_type="order.created", payload={}, status="failed",
        attempts=8, max_attempts=8, available_at=now,
    ))
    db.commit()


def test_foreign_customer_issue_delivery_ids_are_denied_and_lists_exclude_tenant_a():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    _seed(db)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("reads-b")
    try:
        with TestClient(app) as client:
            # Foreign ids: 404, and nothing changes.
            assert client.patch(
                "/api/v1/customers/customer-owned-by-a/consent",
                json={"consent_status": "granted"},
            ).status_code == 404
            assert client.patch(
                "/api/v1/issues/issue-owned-by-a",
                json={"status": "closed"},
            ).status_code == 404
            assert client.get(
                "/api/v1/webhooks/endpoints/endpoint-owned-by-a/deliveries"
            ).status_code == 404
            assert client.post(
                "/api/v1/webhooks/deliveries/delivery-owned-by-a/retry"
            ).status_code == 404

            db.expire_all()
            assert db.get(Customer, "customer-owned-by-a").consent_status == "unknown"
            assert db.get(Issue, "issue-owned-by-a").status == "open"
            assert db.get(WebhookDelivery, "delivery-owned-by-a").status == "failed"

            # List endpoints: tenant B sees none of tenant A's rows.
            for path in ("/api/v1/orders", "/api/v1/customers", "/api/v1/audit/events",
                         "/api/v1/issues"):
                response = client.get(path)
                assert response.status_code == 200, path
                body = json.dumps(response.json())
                for secret in ("ext-a-order-secret", "ext-a-cust-secret", "A issue secret",
                               "audit-owned-by-a", "customer-owned-by-a", "issue-owned-by-a"):
                    assert secret not in body, (path, secret)

            # The owning tenant still reaches its own records.
            app.dependency_overrides[get_tenant_principal] = (
                lambda: TenantPrincipal("reads-a")
            )
            assert client.patch(
                "/api/v1/customers/customer-owned-by-a/consent",
                json={"consent_status": "granted"},
            ).status_code == 200
            assert client.patch(
                "/api/v1/issues/issue-owned-by-a",
                json={"status": "closed"},
            ).status_code == 200
            assert client.get(
                "/api/v1/webhooks/endpoints/endpoint-owned-by-a/deliveries"
            ).status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
