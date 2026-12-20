from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import BusinessBranch, BusinessProduct
from cfi.db.session import get_db
from cfi.schemas.catalog import BranchCreate, BranchUpdate, ProductCreate, ProductUpdate
from cfi.services.collection import ensure_tenant
from cfi.services.audit import record_audit_event

router = APIRouter(prefix="/catalog", tags=["business-catalog"])


@router.post("/branches", status_code=201)
def create_branch(
    payload: BranchCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    ensure_tenant(db, principal.tenant_id)
    branch = BusinessBranch(
        id=uuid4().hex,
        tenant_id=principal.tenant_id,
        **payload.model_dump(),
    )
    db.add(branch)
    record_audit_event(db, principal.tenant_id, "branch.created", "branch", branch.id)
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/branches")
def list_branches(
    include_inactive: bool = False,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    query = db.query(BusinessBranch).filter_by(tenant_id=principal.tenant_id)
    if principal.role == "staff":
        query = query.filter_by(id=principal.branch_id, active=True)
    if not include_inactive:
        query = query.filter_by(active=True)
    return query.order_by(BusinessBranch.name.asc()).all()


@router.patch("/branches/{branch_id}")
def update_branch(
    branch_id: str,
    payload: BranchUpdate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    branch = db.query(BusinessBranch).filter_by(
        id=branch_id, tenant_id=principal.tenant_id
    ).first()
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(branch, key, value)
    record_audit_event(db, principal.tenant_id, "branch.updated", "branch", branch.id,
                       {"changed_fields": sorted(changes)})
    db.commit()
    db.refresh(branch)
    return branch


@router.post("/products", status_code=201)
def create_product(
    payload: ProductCreate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    ensure_tenant(db, principal.tenant_id)
    product = BusinessProduct(
        id=uuid4().hex,
        tenant_id=principal.tenant_id,
        **payload.model_dump(),
    )
    db.add(product)
    record_audit_event(db, principal.tenant_id, "product.created", "product", product.id)
    db.commit()
    db.refresh(product)
    return product


@router.get("/products")
def list_products(
    include_inactive: bool = False,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    query = db.query(BusinessProduct).filter_by(tenant_id=principal.tenant_id)
    if not include_inactive:
        query = query.filter_by(active=True)
    return query.order_by(BusinessProduct.name.asc()).all()


@router.patch("/products/{product_id}")
def update_product(
    product_id: str,
    payload: ProductUpdate,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    product = db.query(BusinessProduct).filter_by(
        id=product_id, tenant_id=principal.tenant_id
    ).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(product, key, value)
    record_audit_event(db, principal.tenant_id, "product.updated", "product", product.id,
                       {"changed_fields": sorted(changes)})
    db.commit()
    db.refresh(product)
    return product
