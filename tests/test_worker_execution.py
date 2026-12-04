from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import AnalysisJob, AnalysisRun
from cfi.services.collection import collect_feedback_batch
from cfi.services.jobs import (
    claim_job,
    enqueue_baseline_analysis,
    finish_job_with_analysis,
)
from cfi.services.quality import validate_pending_feedback
from cfi.worker import process_one


def test_worker_processes_tenant_scoped_baseline_job(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    collect_feedback_batch(
        db,
        "worker-tenant",
        "csv",
        [{"external_id": "worker-1", "rating": 2, "text": "Slow service"}],
        True,
    )
    validate_pending_feedback(db, "worker-tenant")
    job = enqueue_baseline_analysis(db, "worker-tenant", "worker-test")
    job_id = job.id
    db.close()

    monkeypatch.setattr("cfi.worker.SessionLocal", factory)
    assert process_one("test-worker") is True

    check = factory()
    stored_job = check.get(AnalysisJob, job_id)
    analysis = check.query(AnalysisRun).filter_by(tenant_id="worker-tenant").one()
    assert stored_job.status == "completed"
    assert analysis.records_covered == 1
    assert analysis.provider == "deterministic"
    check.close()


def test_stale_worker_cannot_publish_analysis_after_lease_is_reclaimed():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    job = enqueue_baseline_analysis(db, "worker-fence-tenant", "worker-fence")
    claimed = claim_job(db, "worker-old")
    assert claimed is not None

    claimed.locked_by = "worker-new"
    db.commit()

    accepted = finish_job_with_analysis(
        db,
        job.id,
        "worker-old",
        {"records_covered": 7, "summary": "stale"},
    )
    assert accepted is False
    db.refresh(job)
    assert job.status == "running"
    assert job.locked_by == "worker-new"
    assert db.query(AnalysisRun).filter_by(tenant_id="worker-fence-tenant").count() == 0

    accepted = finish_job_with_analysis(
        db,
        job.id,
        "worker-new",
        {"records_covered": 2, "summary": "current"},
    )
    assert accepted is True
    db.refresh(job)
    assert job.status == "completed"
    assert db.query(AnalysisRun).filter_by(tenant_id="worker-fence-tenant").count() == 1
    db.close()


def test_analysis_result_and_job_acknowledgement_roll_back_together():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    job = enqueue_baseline_analysis(db, "worker-atomic-tenant", "worker-atomic")
    claimed = claim_job(db, "worker-atomic")
    assert claimed is not None

    try:
        finish_job_with_analysis(
            db,
            job.id,
            "worker-atomic",
            {"records_covered": object()},
        )
    except (TypeError, ValueError):
        db.rollback()
    else:
        raise AssertionError("A non-serializable result should fail the transaction")

    db.refresh(job)
    assert job.status == "running"
    assert job.locked_by == "worker-atomic"
    assert db.query(AnalysisRun).filter_by(tenant_id="worker-atomic-tenant").count() == 0
    db.close()
