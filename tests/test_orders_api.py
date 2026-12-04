from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import AuditEvent, BusinessBranch, Customer, Order, OrderItem, Tenant
from cfi.db.session import get_db


def make_client(tenant_id="orders-a"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([Tenant(id=tenant_id, name=tenant_id), Tenant(id="orders-b", name="B")])
    db.commit()
    def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal(tenant_id)
    return TestClient(app), db


def test_customer_consent_and_order_total_are_tenant_scoped():
    client, db = make_client()
    try:
        customer = client.post("/api/v1/customers", json={
            "external_ref": "pos-customer-1", "display_name": "Guest", "consent_status": "unknown"
        })
        assert customer.status_code == 201
        customer_id = customer.json()["id"]
        assert customer.json()["consent_status"] == "unknown"

        branch = BusinessBranch(id="branch-a", tenant_id="orders-a", name="Main")
        db.add(branch)
        db.commit()
        order = client.post("/api/v1/orders", json={
            "external_id": "pos-order-1", "branch_id": "branch-a", "customer_id": customer_id,
            "items": [{"product_name": "Latte", "quantity": "2", "unit_price": "45.00"}]
        })
        assert order.status_code == 201
        assert order.json()["total_amount"] == "90.00"
        assert len(order.json()["items"]) == 1

        consent = client.patch(f"/api/v1/customers/{customer_id}/consent", json={"consent_status": "granted"})
        assert consent.status_code == 200
        assert consent.json()["consent_status"] == "granted"
        assert client.post("/api/v1/orders", json={
            "external_id": "cross-tenant", "customer_id": "not-owned",
            "items": [{"product_name": "Coffee", "quantity": "1", "unit_price": "10"}]
        }).status_code == 422
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()


def test_duplicate_external_customer_and_order_ids_are_rejected():
    client, db = make_client()
    try:
        body = {"external_ref": "cust-1"}
        assert client.post("/api/v1/customers", json=body).status_code == 201
        assert client.post("/api/v1/customers", json=body).status_code == 409
        order = {"external_id": "order-1", "items": [{"product_name": "Tea", "quantity": "1", "unit_price": "5"}]}
        assert client.post("/api/v1/orders", json=order).status_code == 201
        assert client.post("/api/v1/orders", json=order).status_code == 409
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()



def test_privacy_deletion_removes_customer_order_graph():
    client, db = make_client()
    try:
        customer = client.post("/api/v1/customers", json={"external_ref": "delete-customer"})
        assert customer.status_code == 201
        order = client.post("/api/v1/orders", json={
            "external_id": "delete-order", "customer_id": customer.json()["id"],
            "items": [{"product_name": "Espresso", "quantity": "1", "unit_price": "30"}],
        })
        assert order.status_code == 201
        deleted = client.delete("/api/v1/privacy/data?confirm=true")
        assert deleted.status_code == 200
        assert deleted.json()["deleted_records"]["order_items"] == 1
        assert db.query(OrderItem).count() == 0
        assert db.query(Order).count() == 0
        assert db.query(Customer).count() == 0
        assert db.query(AuditEvent).count() == 0
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()



def test_audit_events_are_tenant_scoped_and_read_only():
    client, db = make_client()
    try:
        customer = client.post("/api/v1/customers", json={"external_ref": "audit-customer"})
        assert customer.status_code == 201
        events = client.get("/api/v1/audit/events")
        assert events.status_code == 200
        assert any(event["action"] == "customer.created" for event in events.json())
        filtered = client.get("/api/v1/audit/events?action=customer.created")
        assert len(filtered.json()) == 1
        app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("orders-b")
        assert client.get("/api/v1/audit/events").json() == []
        assert client.post("/api/v1/audit/events", json={}).status_code == 405
    finally:
        app.dependency_overrides.clear()
        client.close()
        db.close()
