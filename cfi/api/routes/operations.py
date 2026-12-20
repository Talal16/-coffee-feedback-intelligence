from datetime import datetime, timezone
from uuid import uuid4

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cfi.ai.providers.gemini import analyze_feedback as gemini_analyze_feedback
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import AnalysisJob, AnalysisRun, CollectionRun, Feedback, Issue
from cfi.db.session import get_db
from cfi.schemas.operations import AnalysisOptions, CollectionStart, IssueCreate, IssueUpdate
from cfi.services.action_approval import ApprovalError, decide_issue
from cfi.services.analysis import analyze_validated_feedback
from cfi.services.collection import ensure_tenant
from cfi.services.quality import validate_pending_feedback
from cfi.services.jobs import enqueue_baseline_analysis
from cfi.services.ai_governance import consume_ai_request
from cfi.services import customer_thread
from cfi.services.audit import record_audit_event
from cfi.services.growth_intelligence import record_server_event
from cfi.services.outcome_verification import verify_outcome

router = APIRouter(tags=["operations"])


@router.post("/collection/runs")
def start_collection(
    payload: CollectionStart,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if not payload.permissions_verified:
        raise HTTPException(status_code=403, detail="Verify source permissions before collecting")
    ensure_tenant(db, principal.tenant_id)
    run = CollectionRun(
        id=str(uuid4()),
        tenant_id=principal.tenant_id,
        source_id=payload.source_id,
        connector_type=payload.connector_type,
        status="pending",
        permissions_verified=True,
        manifest={"analysis_status": "pending"},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {
        "run_id": run.id,
        "status": run.status,
        "analysis_status": "pending",
        "note": "This endpoint registers a run; connector execution is not yet implemented.",
    }


@router.post("/quality/validate")
def run_quality(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    result = validate_pending_feedback(db, principal.tenant_id)
    if result["accepted_count"]:
        job = enqueue_baseline_analysis(
            db, principal.tenant_id, dedupe_key="validated-feedback-baseline"
        )
        result["analysis_job"] = {"job_id": job.id, "status": job.status}
    else:
        result["analysis_job"] = None
    return result


@router.post("/analysis/run")
def run_analysis(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
    payload: AnalysisOptions = Body(default=AnalysisOptions()),
):
    settings = get_settings()
    provider = "deterministic"
    model = "baseline-v1"
    if payload.confirm_external_processing:
        if not settings.cfi_external_ai_enabled or not settings.gemini_api_key:
            raise HTTPException(status_code=403, detail="External Gemini analysis is not enabled/configured")
        rows = (
            db.query(Feedback)
            .filter_by(tenant_id=principal.tenant_id, quality_status="validated")
            .order_by(Feedback.occurred_at.desc())
            .limit(200)
            .all()
        )
        if not rows:
            raise HTTPException(status_code=409, detail="No validated feedback is available for analysis")
        consume_ai_request(db, principal.tenant_id)
        records = [
            {
                "id": row.id,
                "rating": row.rating,
                "text": row.text,
                "branch_id": row.branch_id,
                "product_id": row.product_id,
                "source": row.source,
                "occurred_at": row.occurred_at.isoformat(),
            }
            for row in rows
        ]
        try:
            result = gemini_analyze_feedback(records, settings.gemini_api_key, settings.gemini_model)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=502,
                detail="Gemini analysis failed; no source records were changed",
            ) from exc
        provider = "gemini"
        model = settings.gemini_model
    else:
        result = analyze_validated_feedback(db, principal.tenant_id)

    run = AnalysisRun(
        id=str(uuid4()),
        tenant_id=principal.tenant_id,
        status="completed",
        provider=provider,
        model=model,
        records_covered=result["records_covered"],
        result=result,
    )
    db.add(run)
    record_server_event(db, "feedback_analysis_completed", tenant_id=principal.tenant_id)
    db.commit()
    return {"run_id": run.id, "provider": provider, "model": model, **result}


@router.get("/insights/latest")
def latest_analysis(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    """Refresh the free baseline when validated feedback has changed.

    Dashboard loads never send customer content to an external model. Gemini remains
    a separate explicit action with deployment-level and per-request consent.
    """
    latest_run = (
        db.query(AnalysisRun)
        .filter_by(tenant_id=principal.tenant_id)
        .order_by(AnalysisRun.created_at.desc())
        .first()
    )
    latest_validated_feedback = (
        db.query(Feedback.created_at)
        .filter_by(tenant_id=principal.tenant_id, quality_status="validated")
        .order_by(Feedback.created_at.desc())
        .first()
    )

    if latest_validated_feedback is None:
        return {
            "analysis": latest_run.result if latest_run else None,
            "created_at": latest_run.created_at if latest_run else None,
            "analysis_status": "awaiting_validated_data",
            "auto_refreshed": False,
        }

    feedback_created_at = latest_validated_feedback[0]
    stale = latest_run is None or (
        feedback_created_at.replace(tzinfo=None)
        > latest_run.created_at.replace(tzinfo=None)
    )
    if stale:
        queued_job = (
            db.query(AnalysisJob)
            .filter(
                AnalysisJob.tenant_id == principal.tenant_id,
                AnalysisJob.job_type == "analysis.baseline",
                AnalysisJob.status.in_(["pending", "running"]),
            )
            .order_by(AnalysisJob.created_at.desc())
            .first()
        )
        if queued_job is not None:
            return {
                "analysis": latest_run.result if latest_run else None,
                "created_at": latest_run.created_at if latest_run else None,
                "analysis_status": "queued",
                "job_id": queued_job.id,
                "auto_refreshed": False,
            }
        result = analyze_validated_feedback(db, principal.tenant_id)
        latest_run = AnalysisRun(
            id=str(uuid4()),
            tenant_id=principal.tenant_id,
            status="completed",
            provider="deterministic",
            model="baseline-v1",
            records_covered=result["records_covered"],
            result=result,
        )
        db.add(latest_run)
        db.commit()
        db.refresh(latest_run)
        return {
            "analysis": latest_run.result,
            "created_at": latest_run.created_at,
            "analysis_status": "fresh",
            "auto_refreshed": True,
        }

    return {
        "analysis": latest_run.result,
        "created_at": latest_run.created_at,
        "analysis_status": "fresh",
        "auto_refreshed": False,
    }


@router.post("/issues", status_code=201)
def create_issue(
    payload: IssueCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    ensure_tenant(db, principal.tenant_id)
    evidence_ids = list(dict.fromkeys(payload.evidence_ids))
    if evidence_ids:
        matched = {
            row.id for row in db.query(Feedback.id).filter(
                Feedback.tenant_id == principal.tenant_id,
                Feedback.id.in_(evidence_ids),
            ).all()
        }
        if matched != set(evidence_ids):
            raise HTTPException(
                status_code=422,
                detail="Every evidence ID must belong to this tenant",
            )
    issue = Issue(
        id=str(uuid4()),
        tenant_id=principal.tenant_id,
        **{**payload.model_dump(), "evidence_ids": evidence_ids},
    )
    db.add(issue)
    record_audit_event(db, principal.tenant_id, "issue.created", "issue", issue.id,
                       {"priority": issue.priority})
    db.commit()
    db.refresh(issue)
    return issue


@router.get("/issues")
def list_issues(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    return (
        db.query(Issue)
        .filter_by(tenant_id=principal.tenant_id)
        .order_by(Issue.created_at.desc())
        .all()
    )


class IssueApprovalDecision(BaseModel):
    approve: bool


@router.post("/issues/{issue_id}/approval")
def decide_issue_approval(
    issue_id: str,
    payload: IssueApprovalDecision,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    try:
        decide_issue(db, issue, principal.role, principal.api_key_id or principal.role, payload.approve)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    record_audit_event(db, principal.tenant_id, "issue.approval_decided", "issue", issue.id,
                       {"approval_status": issue.approval_status})
    db.commit()
    db.refresh(issue)
    return issue


@router.patch("/issues/{issue_id}")
def update_issue(
    issue_id: str,
    payload: IssueUpdate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    changes = payload.model_dump(exclude_unset=True)
    if "outcome_value" in changes and changes["outcome_value"] is not None:
        if issue.baseline_value is None or issue.target_value is None:
            raise HTTPException(status_code=422, detail="Set a measurable baseline and target before recording an outcome")
        changes["outcome_recorded_at"] = datetime.now(timezone.utc)
    was_done = issue.status in customer_thread.DONE_STATUSES
    was_met = issue.outcome_value is not None and verify_outcome(issue)["status"] == "target_met"
    for key, value in changes.items():
        setattr(issue, key, value)
    record_audit_event(db, principal.tenant_id, "issue.updated", "issue", issue.id,
                       {"changed_fields": sorted(k for k in changes if k != "outcome_recorded_at")})
    if not was_done and changes.get("status") in customer_thread.DONE_STATUSES:
        record_server_event(db, "action_completed", tenant_id=principal.tenant_id)
    if not was_met and changes.get("outcome_value") is not None \
            and verify_outcome(issue)["status"] == "target_met":
        record_server_event(db, "outcome_verified", tenant_id=principal.tenant_id, experiment_status="verified")
    if changes.get("status") in customer_thread.DONE_STATUSES:
        # Close the loop: tell the customers behind this improvement that it is fixed (app + gated WhatsApp).
        customer_thread.notify_fixed(db, issue, principal.api_key_id or principal.role)
    db.commit()
    db.refresh(issue)
    return issue
