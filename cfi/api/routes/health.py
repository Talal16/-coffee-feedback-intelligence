from fastapi import APIRouter, HTTPException
from sqlalchemy import func, text

from cfi.db.models import AnalysisJob
from cfi.db.session import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe: the API process is responsive."""
    return {"status": "ok", "service": "cfi-api"}


@router.get("/health/ready")
def readiness() -> dict:
    """Readiness probe with database and queue visibility; never returns tenant content."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        pending_jobs = (
            db.query(func.count(AnalysisJob.id))
            .filter(AnalysisJob.status == "pending")
            .scalar()
        )
        running_jobs = (
            db.query(func.count(AnalysisJob.id))
            .filter(AnalysisJob.status == "running")
            .scalar()
        )
        failed_jobs = (
            db.query(func.count(AnalysisJob.id))
            .filter(AnalysisJob.status == "failed")
            .scalar()
        )
        return {
            "status": "ready",
            "database": "connected",
            "queue": {
                "pending": pending_jobs or 0,
                "running": running_jobs or 0,
                "failed": failed_jobs or 0,
            },
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database readiness check failed") from exc
    finally:
        db.close()
