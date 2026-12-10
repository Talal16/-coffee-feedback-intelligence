"""Growth endpoints: milestone prompts and the monthly summary. Tenant-scoped, read-only except milestone marking."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.growth import monthly_summary, pending_milestones

router = APIRouter(prefix="/growth", tags=["growth"])


@router.get("/milestones")
def get_milestones(principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    """Returns milestones reached since the last call. Each one is reported once."""
    return pending_milestones(db, principal.tenant_id)


@router.get("/monthly-summary")
def get_monthly_summary(principal: TenantPrincipal = Depends(get_tenant_principal),
                        db: Session = Depends(get_db)):
    return monthly_summary(db, principal.tenant_id)
