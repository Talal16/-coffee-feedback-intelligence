"""Tenant-scoped pseudonymous customers and order intelligence ingestion."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import BusinessBranch, BusinessProduct, Customer, Order, OrderItem
from cfi.db.session import get_db
from cfi.schemas.orders import CustomerConsentUpdate, CustomerCreate, OrderCreate
from cfi.services.collection import ensure_tenant
from cfi.services.audit import record_audit_event

router = APIRouter(tags=["orders-customers"])
CENT = Decimal("0.01")


def _customer_view(row: Customer) -> dict:
    return {
        "id": row.id, "external_ref": row.external_ref, "display_name": row.display_name,
        "consent_status": row.consent_status, "consent_updated_at": row.consent_updated_at,
        "created_at": row.created_at,
    }


@router.post("/customers", status_code=201)
def create_customer(payload: CustomerCreate,
                    principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    row = Customer(
        id=str(uuid4()), tenant_id=principal.tenant_id,
        external_ref=payload.external_ref, display_name=payload.display_name,
        contact_hash=payload.contact_hash, consent_status=payload.consent_status,
        consent_updated_at=datetime.now(timezone.utc) if payload.consent_status != "unknown" else None,
    )
    db.add(row)
    record_audit_event(db, principal.tenant_id, "customer.created", "customer", row.id,
                       {"consent_status": row.consent_status})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Customer external_ref already exists") from exc
    db.refresh(row)
    return _customer_view(row)


@router.get("/customers")
def list_customers(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                   principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    rows = (db.query(Customer).filter_by(tenant_id=principal.tenant_id)
            .order_by(Customer.created_at.desc()).offset(offset).limit(limit).all())
    return [_customer_view(row) for row in rows]


@router.patch("/customers/{customer_id}/consent")
def update_customer_consent(customer_id: str, payload: CustomerConsentUpdate,
                            principal: TenantPrincipal = Depends(get_tenant_principal),
                            db: Session = Depends(get_db)):
    row = db.query(Customer).filter_by(id=customer_id, tenant_id=principal.tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    row.consent_status = payload.consent_status
    row.consent_updated_at = datetime.now(timezone.utc)
    record_audit_event(db, principal.tenant_id, "customer.consent_updated", "customer", row.id,
                       {"consent_status": row.consent_status})
    db.commit()
    db.refresh(row)
    return _customer_view(row)


@router.post("/orders", status_code=201)
def create_order(payload: OrderCreate,
                 principal: TenantPrincipal = Depends(get_tenant_principal),
                 db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    if db.query(Order.id).filter_by(tenant_id=principal.tenant_id, external_id=payload.external_id).first():
        raise HTTPException(status_code=409, detail="Order external_id already exists")
    if payload.branch_id and not db.query(BusinessBranch.id).filter_by(
        id=payload.branch_id, tenant_id=principal.tenant_id, active=True
    ).first():
        raise HTTPException(status_code=422, detail="Branch must be active and belong to this tenant")
    if payload.customer_id and not db.query(Customer.id).filter_by(
        id=payload.customer_id, tenant_id=principal.tenant_id
    ).first():
        raise HTTPException(status_code=422, detail="Customer must belong to this tenant")

    now = datetime.now(timezone.utc)
    order_id = str(uuid4())
    items = []
    total = Decimal("0.00")
    for item in payload.items:
        if item.product_id:
            product = db.query(BusinessProduct.id, BusinessProduct.name).filter_by(
                id=item.product_id, tenant_id=principal.tenant_id, active=True
            ).first()
            if product is None:
                raise HTTPException(status_code=422, detail="Every product must be active and belong to this tenant")
        item_total = (item.quantity * item.unit_price).quantize(CENT, rounding=ROUND_HALF_UP)
        total += item_total
        items.append(OrderItem(
            id=str(uuid4()), tenant_id=principal.tenant_id, order_id=order_id,
            product_id=item.product_id,
            product_name=item.product_name,
            quantity=item.quantity, unit_price=item.unit_price, total_amount=item_total,
        ))
    order = Order(
        id=order_id, tenant_id=principal.tenant_id, external_id=payload.external_id,
        branch_id=payload.branch_id, customer_id=payload.customer_id,
        status=payload.status, currency=payload.currency, total_amount=total,
        occurred_at=payload.occurred_at or now,
    )
    db.add(order)
    db.add_all(items)
    record_audit_event(db, principal.tenant_id, "order.created", "order", order.id,
                       {"currency": order.currency, "item_count": len(items),
                        "total_amount": str(total)})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Order conflicts with an existing record") from exc
    db.refresh(order)
    return {
        "id": order.id, "external_id": order.external_id, "branch_id": order.branch_id,
        "customer_id": order.customer_id, "status": order.status, "currency": order.currency,
        "total_amount": str(order.total_amount), "occurred_at": order.occurred_at,
        "items": [{"product_id": x.product_id, "product_name": x.product_name,
                   "quantity": str(x.quantity), "unit_price": str(x.unit_price),
                   "total_amount": str(x.total_amount)} for x in items],
    }


@router.get("/orders")
def list_orders(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    rows = (db.query(Order).filter_by(tenant_id=principal.tenant_id)
            .order_by(Order.occurred_at.desc()).offset(offset).limit(limit).all())
    results = []
    for row in rows:
        items = db.query(OrderItem).filter_by(tenant_id=principal.tenant_id, order_id=row.id).all()
        results.append({
            "id": row.id, "external_id": row.external_id, "branch_id": row.branch_id,
            "customer_id": row.customer_id, "status": row.status, "currency": row.currency,
            "total_amount": str(row.total_amount), "occurred_at": row.occurred_at,
            "items": [{"product_id": x.product_id, "product_name": x.product_name,
                       "quantity": str(x.quantity), "unit_price": str(x.unit_price),
                       "total_amount": str(x.total_amount)} for x in items],
        })
    return results
