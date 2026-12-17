import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import (
    AnalysisJob, AnalysisRun, BusinessBranch, BusinessProduct, CollectionRun,
    Feedback, Issue, PublicRateLimit, QRTarget, Tenant, TenantAISettings,
    Customer, Order, OrderItem, AuditEvent, WebhookEndpoint, WebhookDelivery, APIKey,
    Competitor, CompetitorItem, CompetitorSource, TenantBrandAsset, FeedbackAttachment, FeedbackCase, FeedbackMessage, PortalCustomer, DiscoveryBrief,
)
from cfi.db.session import get_db

router = APIRouter(prefix="/privacy", tags=["privacy"])


@router.get("/export")
def export_tenant_data(
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    tenant = db.get(Tenant, principal.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")

    collections = [
        ("feedback", Feedback),
        ("collection_runs", CollectionRun),
        ("analysis_runs", AnalysisRun),
        ("analysis_jobs", AnalysisJob),
        ("issues", Issue),
        ("qr_targets", QRTarget),
        ("branches", BusinessBranch),
        ("products", BusinessProduct),
        ("ai_settings", TenantAISettings),
        ("customers", Customer),
        ("orders", Order),
        ("order_items", OrderItem),
        ("audit_events", AuditEvent),
        ("webhook_endpoints", WebhookEndpoint),
        ("webhook_deliveries", WebhookDelivery),
        ("feedback_cases", FeedbackCase),
        ("feedback_messages", FeedbackMessage),
        ("portal_customers", PortalCustomer),
        ("competitors", Competitor),
        ("competitor_sources", CompetitorSource),
        ("competitor_items", CompetitorItem),
        ("discovery_briefs", DiscoveryBrief),
    ]
    payload = {
        "schema_version": "1.0",
        "exported_at": datetime.now(timezone.utc),
        "tenant": tenant,
    }
    for key, model in collections:
        payload[key] = db.query(model).filter_by(tenant_id=principal.tenant_id).all()
    payload["api_keys"] = [{
        "id": row.id, "name": row.name, "key_prefix": row.key_prefix, "role": row.role,
        "expires_at": row.expires_at, "revoked_at": row.revoked_at,
        "last_used_at": row.last_used_at, "created_at": row.created_at,
    } for row in db.query(APIKey).filter_by(tenant_id=principal.tenant_id).all()]

    encoded = jsonable_encoder(payload)
    return Response(
        content=json.dumps(encoded, ensure_ascii=False),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="cfi-data-export.json"'
        },
    )


@router.delete("/data")
def delete_tenant_data(
    confirm: bool = Query(default=False),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to permanently delete this tenant and all associated data",
        )
    tenant = db.get(Tenant, principal.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")

    tenant_jobs = (
        db.query(AnalysisJob)
        .filter_by(tenant_id=principal.tenant_id)
        .with_for_update()
        .all()
    )
    tenant_deliveries = (
        db.query(WebhookDelivery)
        .filter_by(tenant_id=principal.tenant_id)
        .with_for_update()
        .all()
    )
    active_deliveries = [delivery for delivery in tenant_deliveries if delivery.status == "delivering"]
    if any(job.status == "running" for job in tenant_jobs) or active_deliveries:
        raise HTTPException(
            status_code=409,
            detail="A background job or webhook delivery is running for this tenant; retry deletion after it finishes",
        )

    counts = {}
    for key, model in (
        ("competitor_items", CompetitorItem),
        ("competitor_sources", CompetitorSource),
        ("competitors", Competitor),
        ("discovery_briefs", DiscoveryBrief),
        ("brand_assets", TenantBrandAsset),
        ("feedback_messages", FeedbackMessage),
        ("feedback_attachments", FeedbackAttachment),
        ("feedback_cases", FeedbackCase),
        ("portal_customers", PortalCustomer),
        ("api_keys", APIKey),
        ("webhook_deliveries", WebhookDelivery),
        ("webhook_endpoints", WebhookEndpoint),
        ("audit_events", AuditEvent),
        ("order_items", OrderItem),
        ("orders", Order),
        ("customers", Customer),
        ("analysis_jobs", AnalysisJob),
        ("analysis_runs", AnalysisRun),
        ("rate_limit_buckets", PublicRateLimit),
        ("collection_runs", CollectionRun),
        ("issues", Issue),
        ("qr_targets", QRTarget),
        ("feedback", Feedback),
        ("branches", BusinessBranch),
        ("products", BusinessProduct),
        ("ai_settings", TenantAISettings),
    ):
        counts[key] = db.query(model).filter_by(tenant_id=principal.tenant_id).delete(
            synchronize_session=False
        )
    db.delete(tenant)
    db.commit()
    return {
        "status": "deleted",
        "tenant_id": principal.tenant_id,
        "deleted_records": counts,
    }
