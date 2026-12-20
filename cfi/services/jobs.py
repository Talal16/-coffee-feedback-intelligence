"""Durable database-backed job queue for tenant-scoped analysis work."""
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.db.models import AnalysisJob, AnalysisRun, now_utc
from cfi.services.growth_intelligence import record_server_event


def enqueue_baseline_analysis(db: Session, tenant_id: str, dedupe_key: str) -> AnalysisJob:
    existing = db.query(AnalysisJob).filter_by(
        tenant_id=tenant_id, dedupe_key=dedupe_key
    ).first()
    if existing:
        if existing.status in {"pending", "running"}:
            return existing
        existing.status = "pending"
        existing.attempts = 0
        existing.available_at = now_utc()
        existing.locked_at = None
        existing.locked_by = None
        existing.last_error = None
        db.commit()
        db.refresh(existing)
        return existing

    job = AnalysisJob(
        id=str(uuid4()),
        tenant_id=tenant_id,
        job_type="analysis.baseline",
        status="pending",
        dedupe_key=dedupe_key,
        payload={},
        attempts=0,
        max_attempts=5,
        available_at=now_utc(),
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(AnalysisJob).filter_by(
            tenant_id=tenant_id, dedupe_key=dedupe_key
        ).first()
        if existing is None:
            raise
        return existing
    db.refresh(job)
    return job


def claim_job(db: Session, worker_id: str, lease_seconds: int = 300) -> AnalysisJob | None:
    now = now_utc()
    expired = db.query(AnalysisJob).filter(
        AnalysisJob.status == "running",
        AnalysisJob.locked_at < now - timedelta(seconds=lease_seconds),
    ).with_for_update(skip_locked=True).all()
    for job in expired:
        job.locked_at = None
        job.locked_by = None
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.last_error = "WorkerLeaseExpired"
        else:
            job.status = "pending"
            job.available_at = now
    db.flush()

    job = (
        db.query(AnalysisJob)
        .filter(AnalysisJob.status == "pending", AnalysisJob.available_at <= now)
        .order_by(AnalysisJob.created_at.asc())
        .with_for_update(skip_locked=True)
        .first()
    )
    if job is None:
        db.commit()
        return None
    job.status = "running"
    job.locked_at = now
    job.locked_by = worker_id[:120]
    job.attempts += 1
    db.commit()
    db.refresh(job)
    return job


def finish_job(db: Session, job_id: str, worker_id: str) -> None:
    job = db.get(AnalysisJob, job_id)
    if job is None or job.status != "running" or job.locked_by != worker_id:
        return
    job.status = "completed"
    job.locked_at = None
    job.locked_by = None
    job.last_error = None
    db.commit()


def finish_job_with_analysis(
    db: Session, job_id: str, worker_id: str, result: dict
) -> bool:
    """Atomically persist a baseline result and acknowledge the job.

    The conditional update is a fencing check: a worker whose lease was reclaimed
    cannot publish a stale result. The result row and completed status share one
    transaction, so a crash cannot commit one without the other.
    """
    job = db.query(AnalysisJob).filter_by(
        id=job_id, status="running", locked_by=worker_id
    ).first()
    if job is None:
        db.rollback()
        return False

    updated = (
        db.query(AnalysisJob)
        .filter_by(id=job_id, status="running", locked_by=worker_id)
        .update(
            {
                "status": "completed",
                "locked_at": None,
                "locked_by": None,
                "last_error": None,
                "updated_at": now_utc(),
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        return False

    db.add(AnalysisRun(
        id=str(uuid4()),
        tenant_id=job.tenant_id,
        status="completed",
        provider="deterministic",
        model="baseline-v1",
        records_covered=result["records_covered"],
        result=result,
    ))
    record_server_event(db, "feedback_analysis_completed", tenant_id=job.tenant_id)
    db.commit()
    return True


def fail_job(db: Session, job_id: str, worker_id: str, error: Exception) -> None:
    job = db.get(AnalysisJob, job_id)
    if job is None or job.status != "running" or job.locked_by != worker_id:
        return
    job.last_error = type(error).__name__[:500]
    job.locked_at = None
    job.locked_by = None
    if job.attempts >= job.max_attempts:
        job.status = "failed"
        record_server_event(db, "feedback_analysis_failed", tenant_id=job.tenant_id, event_status="failed")
    else:
        job.status = "pending"
        job.available_at = now_utc() + timedelta(seconds=min(3600, 2 ** job.attempts * 15))
    db.commit()
