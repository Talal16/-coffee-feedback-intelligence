from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import AnalysisJob
from cfi.db.session import get_db
from cfi.services.jobs import enqueue_baseline_analysis

router = APIRouter(prefix="/analysis/jobs", tags=["analysis-jobs"])


@router.post("", status_code=202)
def queue_baseline_analysis(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    job = enqueue_baseline_analysis(
        db, principal.tenant_id, dedupe_key="manual-baseline-latest"
    )
    return {
        "job_id": job.id,
        "status": job.status,
        "job_type": job.job_type,
        "attempts": job.attempts,
    }


@router.get("/{job_id}")
def get_analysis_job(
    job_id: str,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter_by(
        id=job_id, tenant_id=principal.tenant_id
    ).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found")
    return {
        "job_id": job.id,
        "status": job.status,
        "job_type": job.job_type,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "last_error": job.last_error,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }
