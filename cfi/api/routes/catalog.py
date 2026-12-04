from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import BusinessBranch, BusinessProduct
from cfi.db.session import get_db
from cfi.schemas.catalog import BranchCreate, BranchUpdate, ProductCreate, ProductUpdate
from cfi.services.collection import ensure_tenant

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
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(branch, key, value)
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
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product
