from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import AnalysisJob, AnalysisRun
from cfi.services.collection import collect_feedback_batch
from cfi.services.jobs import enqueue_baseline_analysis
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
