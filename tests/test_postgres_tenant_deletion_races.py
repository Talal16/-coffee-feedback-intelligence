"""PostgreSQL-only race tests for tenant deletion versus worker claims.

These tests use a dedicated disposable database (cfi_test), never an application
or production database. SQLite cannot verify SELECT FOR UPDATE / SKIP LOCKED.
"""
import os
import threading
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from cfi.db.base import Base
from cfi.db.models import AnalysisJob, Tenant, WebhookDelivery, WebhookEndpoint, now_utc

POSTGRES_URL = os.getenv("CFI_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="CFI_TEST_POSTGRES_URL is required for PostgreSQL row-lock tests",
)


@pytest.fixture(scope="module")
def postgres_sessions():
    from sqlalchemy.engine import make_url

    parsed = make_url(POSTGRES_URL)
    if parsed.get_backend_name() != "postgresql":
        pytest.fail("CFI_TEST_POSTGRES_URL must use PostgreSQL")
    if parsed.database != "cfi_test" or parsed.host not in {"localhost", "127.0.0.1", "postgres"}:
        pytest.fail("PostgreSQL race tests are restricted to the disposable cfi_test database")

    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    engine.dispose()


def _create_pending_job(factory):
    tenant_id = f"delete-race-{uuid4().hex}"
    job_id = str(uuid4())
    with factory() as db:
        db.add(Tenant(id=tenant_id, name="Synthetic deletion race tenant"))
        db.flush()
        db.add(
            AnalysisJob(
                id=job_id,
                tenant_id=tenant_id,
                job_type="analysis.baseline",
                status="pending",
                dedupe_key=f"race-{uuid4().hex}",
                payload={},
                attempts=0,
                max_attempts=5,
                available_at=now_utc(),
            )
        )
        db.commit()
    return tenant_id, job_id


def test_deletion_waits_for_claim_and_observes_running_job(postgres_sessions):
    """If a worker wins the row lock, deletion must see its committed running state."""
    factory = postgres_sessions
    tenant_id, job_id = _create_pending_job(factory)
    worker_tx = factory()
    try:
        job = (
            worker_tx.query(AnalysisJob)
            .filter_by(id=job_id, tenant_id=tenant_id)
            .with_for_update()
            .one()
        )
        job.status = "running"
        job.locked_by = "race-test-worker"
        job.locked_at = now_utc()
        worker_tx.flush()

        deletion_finished = threading.Event()
        deletion_observation = []

        def attempt_deletion_lock():
            with factory() as deletion_tx:
                rows = (
                    deletion_tx.query(AnalysisJob)
                    .filter_by(tenant_id=tenant_id)
                    .with_for_update()
                    .all()
                )
                deletion_observation.extend((row.id, row.status) for row in rows)
                deletion_finished.set()
                deletion_tx.rollback()

        deletion_thread = threading.Thread(target=attempt_deletion_lock, daemon=True)
        deletion_thread.start()
        assert not deletion_finished.wait(timeout=0.25), (
            "deletion should wait while the worker owns the job row lock"
        )

        worker_tx.commit()
        assert deletion_finished.wait(timeout=5), "deletion lock did not resume after worker commit"
        deletion_thread.join(timeout=1)
        assert deletion_observation == [(job_id, "running")]
    finally:
        worker_tx.rollback()
        worker_tx.close()
        with factory() as cleanup:
            cleanup.query(AnalysisJob).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(Tenant).filter_by(id=tenant_id).delete()
            cleanup.commit()


def test_worker_skip_locked_cannot_claim_job_locked_by_deletion(postgres_sessions):
    """If deletion wins first, a worker using SKIP LOCKED must not claim that job."""
    factory = postgres_sessions
    tenant_id, job_id = _create_pending_job(factory)
    deletion_tx = factory()
    worker_tx = factory()
    try:
        locked_rows = (
            deletion_tx.query(AnalysisJob)
            .filter_by(tenant_id=tenant_id)
            .with_for_update()
            .all()
        )
        assert [row.id for row in locked_rows] == [job_id]

        claimed = (
            worker_tx.query(AnalysisJob)
            .filter(
                AnalysisJob.tenant_id == tenant_id,
                AnalysisJob.status == "pending",
                AnalysisJob.available_at <= now_utc(),
            )
            .with_for_update(skip_locked=True)
            .first()
        )
        assert claimed is None, "worker must skip a job locked by the deletion transaction"

        deletion_tx.rollback()
        claimed_after_unlock = (
            worker_tx.query(AnalysisJob)
            .filter_by(id=job_id, tenant_id=tenant_id, status="pending")
            .with_for_update(skip_locked=True)
            .first()
        )
        assert claimed_after_unlock is not None
    finally:
        worker_tx.rollback()
        deletion_tx.rollback()
        worker_tx.close()
        deletion_tx.close()
        with factory() as cleanup:
            cleanup.query(AnalysisJob).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(Tenant).filter_by(id=tenant_id).delete()
            cleanup.commit()


def _create_pending_delivery(factory):
    tenant_id = f"delete-webhook-race-{uuid4().hex}"
    endpoint_id = str(uuid4())
    delivery_id = str(uuid4())
    with factory() as db:
        db.add(Tenant(id=tenant_id, name="Synthetic webhook deletion race tenant"))
        db.flush()
        db.add(
            WebhookEndpoint(
                id=endpoint_id,
                tenant_id=tenant_id,
                url="https://hooks.example.invalid/cfi",
                event_types=["*"],
                active=True,
            )
        )
        db.flush()
        db.add(
            WebhookDelivery(
                id=delivery_id,
                tenant_id=tenant_id,
                endpoint_id=endpoint_id,
                event_id=str(uuid4()),
                event_type="order.created",
                payload={"synthetic": True},
                status="pending",
                attempts=0,
                max_attempts=8,
                available_at=now_utc(),
            )
        )
        db.commit()
    return tenant_id, endpoint_id, delivery_id


def test_deletion_waits_for_webhook_claim_and_rejects_active_delivery(postgres_sessions):
    """A delivery claimed first must be observed as active by tenant deletion."""
    from fastapi import HTTPException

    from cfi.api.dependencies import TenantPrincipal
    from cfi.api.routes.privacy import delete_tenant_data

    factory = postgres_sessions
    tenant_id, _endpoint_id, delivery_id = _create_pending_delivery(factory)
    worker_tx = factory()
    try:
        delivery = (
            worker_tx.query(WebhookDelivery)
            .filter_by(id=delivery_id, tenant_id=tenant_id)
            .with_for_update()
            .one()
        )
        delivery.status = "delivering"
        delivery.locked_by = "race-test-webhook-worker"
        delivery.locked_at = now_utc()
        worker_tx.flush()

        deletion_finished = threading.Event()
        deletion_result = []

        def attempt_deletion():
            with factory() as deletion_tx:
                try:
                    delete_tenant_data(
                        confirm=True,
                        principal=TenantPrincipal(tenant_id=tenant_id, role="owner"),
                        db=deletion_tx,
                    )
                except HTTPException as exc:
                    deletion_result.append(exc.status_code)
                    deletion_tx.rollback()
                finally:
                    deletion_finished.set()

        deletion_thread = threading.Thread(target=attempt_deletion, daemon=True)
        deletion_thread.start()
        assert not deletion_finished.wait(timeout=0.25), (
            "deletion should wait while the webhook worker owns the delivery row lock"
        )

        worker_tx.commit()
        assert deletion_finished.wait(timeout=5), "deletion did not resume after delivery claim commit"
        deletion_thread.join(timeout=1)
        assert deletion_result == [409]
    finally:
        worker_tx.rollback()
        worker_tx.close()
        with factory() as cleanup:
            cleanup.query(WebhookDelivery).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(WebhookEndpoint).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(Tenant).filter_by(id=tenant_id).delete()
            cleanup.commit()


def test_worker_skip_locked_cannot_claim_delivery_locked_by_deletion(postgres_sessions):
    """Deletion locks even pending deliveries, preventing a send after tenant deletion."""
    from cfi.api.dependencies import TenantPrincipal
    from cfi.api.routes.privacy import delete_tenant_data
    from cfi.services.outbound_webhooks import claim_delivery

    factory = postgres_sessions
    tenant_id, _endpoint_id, delivery_id = _create_pending_delivery(factory)
    deletion_tx = factory()
    worker_tx = factory()
    try:
        locked_rows = (
            deletion_tx.query(WebhookDelivery)
            .filter_by(tenant_id=tenant_id)
            .with_for_update()
            .all()
        )
        assert [row.id for row in locked_rows] == [delivery_id]

        claimed = claim_delivery(worker_tx, "race-test-webhook-worker")
        assert claimed is None, "webhook worker must skip deliveries locked by tenant deletion"

        result = delete_tenant_data(
            confirm=True,
            principal=TenantPrincipal(tenant_id=tenant_id, role="owner"),
            db=deletion_tx,
        )
        assert result["status"] == "deleted"
        worker_tx.rollback()
        with factory() as verify:
            assert verify.get(Tenant, tenant_id) is None
            assert verify.get(WebhookDelivery, delivery_id) is None
    finally:
        worker_tx.rollback()
        deletion_tx.rollback()
        worker_tx.close()
        deletion_tx.close()
        with factory() as cleanup:
            cleanup.query(WebhookDelivery).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(WebhookEndpoint).filter_by(tenant_id=tenant_id).delete()
            cleanup.query(Tenant).filter_by(id=tenant_id).delete()
            cleanup.commit()
