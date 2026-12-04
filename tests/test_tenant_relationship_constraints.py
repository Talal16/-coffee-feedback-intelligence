"""Database-level tests for tenant ownership of cross-table references."""
from datetime import datetime, timezone
from decimal import Decimal
import os

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import (
    BusinessBranch,
    BusinessProduct,
    Customer,
    Order,
    OrderItem,
    QRTarget,
    Tenant,
    WebhookDelivery,
    WebhookEndpoint,
)


@pytest.fixture
def db():
    postgres_url = os.getenv("CFI_TEST_POSTGRES_URL")
    if postgres_url:
        # The CI PostgreSQL job runs the Alembic chain first; test the migrated schema.
        engine = create_engine(postgres_url)
        session = sessionmaker(bind=engine)()
        session.execute(text("TRUNCATE TABLE tenants CASCADE"))
        session.commit()
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
    session.add_all([
        Tenant(id="rel-a", name="Tenant A"),
        Tenant(id="rel-b", name="Tenant B"),
    ])
    session.flush()
    session.add_all([
        BusinessBranch(id="branch-a", tenant_id="rel-a", name="A branch"),
        BusinessBranch(id="branch-b", tenant_id="rel-b", name="B branch"),
        BusinessProduct(id="product-a", tenant_id="rel-a", name="A product"),
        BusinessProduct(id="product-b", tenant_id="rel-b", name="B product"),
        Customer(id="customer-a", tenant_id="rel-a", external_ref="a"),
        Customer(id="customer-b", tenant_id="rel-b", external_ref="b"),
        Order(
            id="order-a", tenant_id="rel-a", external_id="a",
            branch_id="branch-a", customer_id="customer-a",
            total_amount=Decimal("10.00"),
        ),
        Order(
            id="order-b", tenant_id="rel-b", external_id="b",
            branch_id="branch-b", customer_id="customer-b",
            total_amount=Decimal("20.00"),
        ),
        WebhookEndpoint(
            id="endpoint-a", tenant_id="rel-a", url="https://a.example.com",
            event_types=["order.created"],
        ),
        WebhookEndpoint(
            id="endpoint-b", tenant_id="rel-b", url="https://b.example.com",
            event_types=["order.created"],
        ),
    ])
    session.commit()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def assert_integrity_rejected(db, row):
    db.add(row)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_order_branch_and_customer_references_cannot_cross_tenants(db):
    assert_integrity_rejected(db, Order(
        id="bad-order-branch", tenant_id="rel-a", external_id="bad-branch",
        branch_id="branch-b", total_amount=Decimal("0.00"),
    ))
    assert_integrity_rejected(db, Order(
        id="bad-order-customer", tenant_id="rel-a", external_id="bad-customer",
        customer_id="customer-b", total_amount=Decimal("0.00"),
    ))


def test_order_items_cannot_reference_foreign_orders_or_products(db):
    assert_integrity_rejected(db, OrderItem(
        id="bad-item-order", tenant_id="rel-a", order_id="order-b",
        product_id="product-a", product_name="A product",
        quantity=Decimal("1"), unit_price=Decimal("1.00"),
        total_amount=Decimal("1.00"),
    ))
    assert_integrity_rejected(db, OrderItem(
        id="bad-item-product", tenant_id="rel-a", order_id="order-a",
        product_id="product-b", product_name="B product",
        quantity=Decimal("1"), unit_price=Decimal("1.00"),
        total_amount=Decimal("1.00"),
    ))


def test_webhook_deliveries_cannot_reference_foreign_endpoints(db):
    assert_integrity_rejected(db, WebhookDelivery(
        id="bad-delivery", tenant_id="rel-a", endpoint_id="endpoint-b",
        event_id="event-bad", event_type="order.created", payload={},
        status="pending", attempts=0, max_attempts=8,
        available_at=datetime.now(timezone.utc),
    ))


def test_qr_targets_cannot_reference_foreign_catalog_records(db):
    assert_integrity_rejected(db, QRTarget(
        id="bad-qr-branch", token="bad-qr-branch-token", tenant_id="rel-a",
        label="Foreign branch", branch_id="branch-b",
    ))
    assert_integrity_rejected(db, QRTarget(
        id="bad-qr-product", token="bad-qr-product-token", tenant_id="rel-a",
        label="Foreign product", product_id="product-b",
    ))
