"""Worker process for durable CFI background jobs."""
import argparse
import os
import socket
import time
from uuid import uuid4

from cfi.db.models import AnalysisRun
from cfi.db.session import SessionLocal
from cfi.services.analysis import analyze_validated_feedback
from cfi.services.jobs import claim_job, fail_job, finish_job
from cfi.services.outbound_webhooks import deliver_one


def process_one(worker_id: str) -> bool:
    db = SessionLocal()
    try:
        if deliver_one(db, worker_id):
            return True
        job = claim_job(db, worker_id)
        if job is None:
            return False
        job_id = job.id
        try:
            if job.job_type != "analysis.baseline":
                raise ValueError("unsupported_job_type")
            result = analyze_validated_feedback(db, job.tenant_id)
            db.add(AnalysisRun(
                id=str(uuid4()),
                tenant_id=job.tenant_id,
                status="completed",
                provider="deterministic",
                model="baseline-v1",
                records_covered=result["records_covered"],
                result=result,
            ))
            db.commit()
            finish_job(db, job_id, worker_id)
        except Exception as exc:
            db.rollback()
            fail_job(db, job_id, worker_id, exc)
        return True
    finally:
        db.close()


def run_worker(once: bool = False, poll_seconds: float = 3.0) -> None:
    worker_id = f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:8]}"
    while True:
        processed = process_one(worker_id)
        if once:
            return
        if not processed:
            time.sleep(max(0.5, poll_seconds))


def main() -> None:
    parser = argparse.ArgumentParser(prog="cfi-worker")
    parser.add_argument("--once", action="store_true", help="Process at most one available job")
    parser.add_argument("--poll-seconds", type=float, default=3.0)
    args = parser.parse_args()
    run_worker(once=args.once, poll_seconds=args.poll_seconds)


if __name__ == "__main__":
    main()
