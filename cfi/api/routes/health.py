from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, text

from cfi.core.config import get_settings
from cfi.db.models import AnalysisJob, WebhookDelivery
from cfi.db.session import SessionLocal

router = APIRouter(tags=["health"])
ANALYSIS_STATES = ("pending", "running", "failed")
WEBHOOK_STATES = ("pending", "delivering", "retrying", "succeeded", "failed")


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe: the API process is responsive."""
    return {"status": "ok", "service": "cfi-api"}


@router.get("/health/ready")
def readiness() -> dict:
    """Readiness probe with aggregate database and queue health."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        analysis = {
            status: db.query(func.count(AnalysisJob.id))
            .filter(AnalysisJob.status == status).scalar() or 0
            for status in ANALYSIS_STATES
        }
        webhooks = {
            status: db.query(func.count(WebhookDelivery.id))
            .filter(WebhookDelivery.status == status).scalar() or 0
            for status in WEBHOOK_STATES
        }
        return {
            "status": "ready",
            "database": "connected",
            "queue": {"analysis": analysis, "webhooks": webhooks},
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database readiness check failed") from exc
    finally:
        db.close()


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Opt-in aggregate Prometheus metrics; no tenant labels or business content."""
    if not get_settings().cfi_metrics_enabled:
        raise HTTPException(status_code=404, detail="Metrics endpoint is disabled")
    db = SessionLocal()
    try:
        analysis_rows = db.query(
            AnalysisJob.status, func.count(AnalysisJob.id)
        ).group_by(AnalysisJob.status).all()
        webhook_rows = db.query(
            WebhookDelivery.status, func.count(WebhookDelivery.id)
        ).group_by(WebhookDelivery.status).all()
        analysis_counts = dict(analysis_rows)
        webhook_counts = dict(webhook_rows)
        lines = [
            "# HELP cfi_database_up Database connectivity status.",
            "# TYPE cfi_database_up gauge",
            "cfi_database_up 1",
            "# HELP cfi_analysis_jobs Current analysis jobs by status.",
            "# TYPE cfi_analysis_jobs gauge",
        ]
        lines.extend(
            f'cfi_analysis_jobs{{status="{status}"}} {analysis_counts.get(status, 0)}'
            for status in ANALYSIS_STATES
        )
        lines.extend([
            "# HELP cfi_webhook_deliveries Current outbound webhook deliveries by status.",
            "# TYPE cfi_webhook_deliveries gauge",
        ])
        lines.extend(
            f'cfi_webhook_deliveries{{status="{status}"}} {webhook_counts.get(status, 0)}'
            for status in WEBHOOK_STATES
        )
        return Response(
            content="\n".join(lines) + "\n",
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Metrics collection failed") from exc
    finally:
        db.close()
