"""PostgreSQL-only webhook lease and concurrent-claim tests.

SQLite does not implement SELECT FOR UPDATE / SKIP LOCKED. These tests are
restricted to a dedicated disposable cfi_test database.
"""
import os
import threading
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from cfi.db.base import Base
from cfi.db.models import Tenant, WebhookDelivery, WebhookEndpoint, now_utc
from cfi.services.outbound_webhooks import LEASE_SECONDS, claim_delivery

POSTGRES_URL = os.getenv("CFI_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="CFI_TEST_POSTGRES_URL is required for PostgreSQL webhook worker tests",
)


@pytest.fixture(scope="module")
def postgres_sessions():
    from sqlalchemy.engine import make_url

    parsed = make_url(POSTGRES_URL)
    if parsed.get_backend_name() != "postgresql":
        pytest.fail("CFI_TEST_POSTGRES_URL must use PostgreSQL")
    if parsed.database != "cfi_test" or parsed.host not in {"localhost", "127.0.0.1", "postgres"}:
        pytest.fail("PostgreSQL worker tests are restricted to the disposable cfi_test database")

    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    engine.dispose()


def _create_delivery(factory, *, attempts=0, max_attempts=8, status="pending", expired=False):
    tenant_id = f"webhook-race-{uuid4().hex}"
    endpoint_id = str(uuid4())
    delivery_id = str(uuid4())
    now = now_utc()
    with factory() as db:
        db.add(Tenant(id=tenant_id, name="Synthetic webhook worker race tenant"))
        db.flush()
        db.add(WebhookEndpoint(
            id=endpoint_id,
            tenant_id=tenant_id,
            url="https://hooks.example.invalid/cfi",
            event_types=["*"],
            active=True,
        ))
        db.flush()
        db.add(WebhookDelivery(
            id=delivery_id,
            tenant_id=tenant_id,
            endpoint_id=endpoint_id,
            event_id=str(uuid4()),
            event_type="order.created",
            payload={"synthetic": True},
            status="delivering" if expired else status,
            attempts=attempts,
            max_attempts=max_attempts,
            available_at=now,
            locked_at=now - timedelta(seconds=LEASE_SECONDS + 5)
            if expired else None,
            locked_by="crashed-worker" if expired else None,
        ))
        db.commit()
    return tenant_id, endpoint_id, delivery_id


def _cleanup(factory, tenant_id):
    with factory() as db:
        db.query(WebhookDelivery).filter_by(tenant_id=tenant_id).delete()
        db.query(WebhookEndpoint).filter_by(tenant_id=tenant_id).delete()
        db.query(Tenant).filter_by(id=tenant_id).delete()
        db.commit()


def test_expired_delivery_lease_is_reclaimed_and_attempt_incremented(postgres_sessions):
    factory = postgres_sessions
    tenant_id, _endpoint_id, delivery_id = _create_delivery(
        factory, attempts=1, max_attempts=3, expired=True
    )
    try:
        with factory() as worker_db:
            recovered = claim_delivery(worker_db, "recovery-worker")
            assert recovered is not None
            assert recovered.id == delivery_id
            assert recovered.status == "delivering"
            assert recovered.attempts == 2
            assert recovered.locked_by == "recovery-worker"
    finally:
        _cleanup(factory, tenant_id)


def test_expired_delivery_at_attempt_limit_is_terminal(postgres_sessions):
    factory = postgres_sessions
    tenant_id, _endpoint_id, delivery_id = _create_delivery(
        factory, attempts=3, max_attempts=3, expired=True
    )
    try:
        with factory() as worker_db:
            assert claim_delivery(worker_db, "recovery-worker") is None
        with factory() as check:
            delivery = check.get(WebhookDelivery, delivery_id)
            assert delivery.status == "failed"
            assert delivery.last_error == "WorkerLeaseExpired"
            assert delivery.attempts == delivery.max_attempts
            assert delivery.locked_by is None
    finally:
        _cleanup(factory, tenant_id)


def test_concurrent_workers_claim_distinct_deliveries(postgres_sessions):
    factory = postgres_sessions
    tenant_id, endpoint_id, _first_id = _create_delivery(factory)
    second_id = str(uuid4())
    with factory() as db:
        db.add(WebhookDelivery(
            id=second_id,
            tenant_id=tenant_id,
            endpoint_id=endpoint_id,
            event_id=str(uuid4()),
            event_type="order.created",
            payload={"synthetic": True},
            status="pending",
            attempts=0,
            max_attempts=8,
            available_at=now_utc(),
        ))
        db.commit()

    barrier = threading.Barrier(2)
    outcomes = []
    errors = []

    def claim(worker_id):
        try:
            with factory() as worker_db:
                barrier.wait(timeout=5)
                delivery = claim_delivery(worker_db, worker_id)
                outcomes.append(delivery.id if delivery else None)
        except Exception as exc:  # propagate thread failures as an assertion
            errors.append(exc)

    workers = [
        threading.Thread(target=claim, args=(f"worker-{index}",), daemon=True)
        for index in range(2)
    ]
    try:
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=10)
        assert not any(worker.is_alive() for worker in workers), "claim workers did not finish"
        assert not errors, f"claim worker raised: {errors!r}"
        assert len(outcomes) == 2
        with factory() as verify:
            expected = {
                row[0]
                for row in verify.query(WebhookDelivery.id).filter_by(tenant_id=tenant_id).all()
            }
        assert set(outcomes) == expected
    finally:
        _cleanup(factory, tenant_id)
