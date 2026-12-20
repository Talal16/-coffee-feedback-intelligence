from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import ActionTask, Issue
from cfi.db.session import get_db
from cfi.services.action_measurement import measure_branch
from cfi.services.action_tasks import ActionTaskError, mark_done, split_action, verify
from cfi.services.audit import record_audit_event

router = APIRouter(tags=["action-tasks"])


class SplitRequest(BaseModel):
    branch_ids: list[str] = Field(min_length=1, max_length=50)
    roles: list[Literal["branch_manager", "staff"]] = Field(min_length=1, max_length=2)


class DoneRequest(BaseModel):
    note: str = Field(default="", max_length=1000)


def _task_out(row: ActionTask) -> dict:
    return {
        "id": row.id, "issue_id": row.issue_id, "branch_id": row.branch_id,
        "assigned_role": row.assigned_role, "title": row.title, "status": row.status,
        "note": row.note, "done_by": row.done_by, "done_at": row.done_at,
        "verified_by": row.verified_by, "verified_at": row.verified_at,
    }


@router.post("/issues/{issue_id}/tasks", status_code=201)
def split_issue(issue_id: str, payload: SplitRequest,
                principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    if principal.role not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="Only an admin or owner can split an action")
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    actor = principal.api_key_id or principal.role
    try:
        rows = split_action(db, issue, payload.branch_ids, payload.roles, actor)
    except ActionTaskError as exc:
        raise HTTPException(status_code=409 if "approved" in str(exc) else 422, detail=str(exc))
    record_audit_event(db, principal.tenant_id, "action.split", "issue", issue.id,
                       {"tasks": len(rows)})
    db.commit()
    return {"created": len(rows), "tasks": [_task_out(r) for r in rows]}


@router.get("/issues/{issue_id}/measurement")
def measure_issue(issue_id: str, branch_id: str = Query(min_length=1, max_length=100),
                  window_days: int = Query(default=14, ge=1, le=90),
                  principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    issue = db.query(Issue).filter_by(id=issue_id, tenant_id=principal.tenant_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Issue not found")
    return measure_branch(db, principal.tenant_id, issue.id, branch_id, window_days)


@router.get("/action-tasks")
def list_tasks(issue_id: str | None = Query(default=None, max_length=36),
               branch_id: str | None = Query(default=None, max_length=100),
               principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    query = db.query(ActionTask).filter_by(tenant_id=principal.tenant_id)
    if principal.role == "staff":
        query = query.filter_by(branch_id=principal.branch_id, assigned_role="staff")
    if issue_id:
        query = query.filter_by(issue_id=issue_id)
    if branch_id:
        query = query.filter_by(branch_id=branch_id)
    return [_task_out(r) for r in query.order_by(ActionTask.created_at.desc()).limit(500).all()]


@router.post("/action-tasks/{task_id}/done")
def done_task(task_id: str, payload: DoneRequest,
              principal: TenantPrincipal = Depends(get_tenant_principal),
              db: Session = Depends(get_db)):
    row = db.query(ActionTask).filter_by(id=task_id, tenant_id=principal.tenant_id).first()
    if principal.role == "staff" and row and (
        row.branch_id != principal.branch_id or row.assigned_role != "staff"
    ):
        row = None
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    actor = principal.api_key_id or principal.role
    try:
        mark_done(db, row, principal.role, actor, payload.note)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ActionTaskError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    record_audit_event(db, principal.tenant_id, "action.task_done", "action_task", row.id, {})
    db.commit()
    return _task_out(row)


@router.post("/action-tasks/{task_id}/verify")
def verify_task(task_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    row = db.query(ActionTask).filter_by(id=task_id, tenant_id=principal.tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    actor = principal.api_key_id or principal.role
    try:
        verify(db, row, principal.role, actor)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ActionTaskError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    record_audit_event(db, principal.tenant_id, "action.task_verified", "action_task", row.id, {})
    db.commit()
    return _task_out(row)
