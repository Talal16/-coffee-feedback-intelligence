"""PostgreSQL-only integration coverage for queue locking and lease recovery.

Set CFI_TEST_POSTGRES_URL to a disposable PostgreSQL database. CI provisions
an isolated postgres service; local SQLite tests intentionally skip this module.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from cfi.db.base import Base
from cfi.db.models import AnalysisJob, AnalysisRun, Tenant, now_utc
from cfi.services.jobs import (
    claim_job,
    enqueue_baseline_analysis,
    finish_job_with_analysis,
)

POSTGRES_URL = os.getenv("CFI_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="CFI_TEST_POSTGRES_URL must point to a disposable PostgreSQL database",
)


@pytest.fixture()
def postgres_sessions():
    engine = create_engine(POSTGRES_URL, pool_size=5, max_overflow=5, pool_pre_ping=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def _seed_tenant(db, tenant_id: str) -> None:
    db.add(Tenant(id=tenant_id, name="PostgreSQL worker integration tenant"))
    db.commit()


def test_concurrent_workers_claim_distinct_jobs_with_skip_locked(postgres_sessions):
    tenant_id = f"pg-{uuid4().hex}"
    setup = postgres_sessions()
    _seed_tenant(setup, tenant_id)
    first = enqueue_baseline_analysis(setup, tenant_id, "concurrent-first")
    second = enqueue_baseline_analysis(setup, tenant_id, "concurrent-second")
    expected_ids = {first.id, second.id}
    setup.close()

    barrier = Barrier(2)

    def claim(worker_id: str):
        db = postgres_sessions()
        try:
            barrier.wait(timeout=10)
            job = claim_job(db, worker_id)
            return job.id if job else None
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(claim, "pg-worker-a"),
            pool.submit(claim, "pg-worker-b"),
        ]
        claimed_ids = {future.result(timeout=20) for future in futures}

    assert claimed_ids == expected_ids

    check = postgres_sessions()
    rows = check.query(AnalysisJob).filter(AnalysisJob.id.in_(expected_ids)).all()
    assert {row.locked_by for row in rows} == {"pg-worker-a", "pg-worker-b"}
    assert {row.status for row in rows} == {"running"}
    check.close()


def test_expired_lease_is_reclaimed_and_attempt_count_increments(postgres_sessions):
    tenant_id = f"pg-{uuid4().hex}"
    db = postgres_sessions()
    _seed_tenant(db, tenant_id)
    job = enqueue_baseline_analysis(db, tenant_id, "lease-recovery")
    job_id = job.id

    first_claim = claim_job(db, "pg-worker-old")
    assert first_claim is not None
    assert first_claim.attempts == 1

    first_claim.locked_at = now_utc() - timedelta(minutes=10)
    db.commit()

    reclaimed = claim_job(db, "pg-worker-new", lease_seconds=300)
    assert reclaimed is not None
    assert reclaimed.id == job_id
    assert reclaimed.locked_by == "pg-worker-new"
    assert reclaimed.status == "running"
    assert reclaimed.attempts == 2
    db.close()


def test_postgres_fences_previous_worker_after_lease_reassignment(postgres_sessions):
    tenant_id = f"pg-{uuid4().hex}"
    db = postgres_sessions()
    _seed_tenant(db, tenant_id)
    job = enqueue_baseline_analysis(db, tenant_id, "stale-owner")
    job_id = job.id
    assert claim_job(db, "pg-worker-old") is not None

    stored = db.get(AnalysisJob, job_id)
    stored.locked_at = now_utc() - timedelta(minutes=10)
    db.commit()
    assert claim_job(db, "pg-worker-new") is not None

    stale_result = finish_job_with_analysis(
        db, job_id, "pg-worker-old", {"records_covered": 99}
    )
    assert stale_result is False
    assert db.query(AnalysisRun).filter_by(tenant_id=tenant_id).count() == 0

    current_result = finish_job_with_analysis(
        db, job_id, "pg-worker-new", {"records_covered": 3}
    )
    assert current_result is True
    db.refresh(stored)
    assert stored.status == "completed"
    assert db.query(AnalysisRun).filter_by(tenant_id=tenant_id).count() == 1
    db.close()
