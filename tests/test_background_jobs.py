from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.services.jobs import claim_job, enqueue_baseline_analysis, fail_job, finish_job


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_job_is_tenant_scoped_deduplicated_and_claimed():
    db = make_session()
    first = enqueue_baseline_analysis(db, "tenant-a", "manual-baseline-latest")
    second = enqueue_baseline_analysis(db, "tenant-a", "manual-baseline-latest")
    other = enqueue_baseline_analysis(db, "tenant-b", "manual-baseline-latest")
    assert first.id == second.id
    assert first.id != other.id

    claimed = claim_job(db, "worker-a")
    assert claimed is not None
    assert claimed.id == first.id
    assert claimed.status == "running"
    assert claimed.attempts == 1
    finish_job(db, claimed.id, "worker-a")
    db.refresh(claimed)
    assert claimed.status == "completed"

    repeated = enqueue_baseline_analysis(db, "tenant-a", "manual-baseline-latest")
    assert repeated.id == first.id
    assert repeated.status == "pending"
    assert repeated.attempts == 0
    db.close()


def test_job_failure_schedules_retry_and_redacts_exception_details():
    db = make_session()
    job = enqueue_baseline_analysis(db, "tenant-a", "retry-test")
    claimed = claim_job(db, "worker-a")
    fail_job(db, claimed.id, "worker-a", RuntimeError("secret detail must not be persisted"))
    db.refresh(job)
    assert job.status == "pending"
    assert job.last_error == "RuntimeError"
    assert "secret" not in (job.last_error or "")
    db.close()


def test_job_becomes_terminal_after_retry_budget_is_exhausted():
    db = make_session()
    job = enqueue_baseline_analysis(db, "tenant-a", "terminal-test")
    job.max_attempts = 1
    db.commit()
    claimed = claim_job(db, "worker-a")
    fail_job(db, claimed.id, "worker-a", TimeoutError("provider timeout"))
    db.refresh(job)
    assert job.status == "failed"
    assert job.attempts == 1
    assert job.last_error == "TimeoutError"
    db.close()
