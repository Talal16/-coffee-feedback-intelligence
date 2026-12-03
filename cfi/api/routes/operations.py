from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.db.models import Issue, AnalysisRun
from cfi.schemas.operations import CollectionStart, IssueCreate, IssueUpdate
from cfi.services.collection import ensure_tenant
from cfi.services.quality import validate_pending_feedback
from cfi.services.analysis import analyze_validated_feedback

router = APIRouter(tags=["operations"])


@router.post("/collection/runs")
def start_collection(payload: CollectionStart, principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    if not payload.permissions_verified:
        raise HTTPException(status_code=403, detail="Verify source permissions before collecting")
    ensure_tenant(db, principal.tenant_id)
    run = __import__("cfi.db.models", fromlist=["CollectionRun"]).CollectionRun(
        id=str(uuid4()), tenant_id=principal.tenant_id, source_id=payload.source_id,
        connector_type=payload.connector_type, status="pending", permissions_verified=True,
        manifest={"analysis_status": "pending"})
    db.add(run); db.commit(); db.refresh(run)
    return {"run_id": run.id, "status": run.status, "analysis_status": "pending"}


@router.post("/quality/validate")
def run_quality(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return validate_pending_feedback(db, principal.tenant_id)


@router.post("/analysis/run")
def run_analysis(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    result = analyze_validated_feedback(db, principal.tenant_id)
    run = AnalysisRun(id=str(uuid4()), tenant_id=principal.tenant_id, status="completed",
                      provider="deterministic", model="baseline-v1",
                      records_covered=result["records_covered"], result=result)
    db.add(run); db.commit()
    return {"run_id": run.id, **result}


@router.get("/insights/latest")
def latest_analysis(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    run = (db.query(AnalysisRun).filter_by(tenant_id=principal.tenant_id)
           .order_by(AnalysisRun.created_at.desc()).first())
    return {"analysis": run.result, "created_at": run.created_at} if run else {"analysis": None}


@router.post("/issues", status_code=201)
def create_issue(payload: IssueCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                 db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    issue = Issue(id=str(uuid4()), tenant_id=principal.tenant_id, **payload.model_dump())
    db.add(issue); db.commit(); db.refresh(issue)
    return issue


@router.get("/issues")
def list_issues(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return db.query(Issue).filter_by(tenant_id=principal.tenant_id).order_by(Issue.created_at.desc()).all()


@router.patch("/issues/{issue_id}")
def update_issue(issue_id: str, payload: IssueUpdate, principal: TenantPrincipal = Depends(get_tenant_principal),
                 db: Session = Depends(get_db)):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(issue, key, value)
    db.commit(); db.refresh(issue)
    return issue
