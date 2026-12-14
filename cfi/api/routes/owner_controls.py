"""Owner controls: feature switches (admin write), monitoring summary (admin), setup checklist.

Every value is per tenant. Writes are audited with the key and new value only.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.models import (
    AnalysisJob,
    BusinessBranch,
    BusinessProduct,
    ConnectorAccount,
    Feedback,
    Issue,
    TenantAISettings,
    WebhookDelivery,
)
from cfi.db.session import get_db
from cfi.services.audit import record_audit_event
from cfi.services.collection import ensure_tenant
from cfi.services.connector_config import ready_providers
from cfi.services.features import FEATURE_DEFAULTS, get_features, set_feature
from cfi.db.models import TenantSetting
from cfi.services.tenant_settings import UnsupportedLanguage, get_language, set_language

features_router = APIRouter(prefix="/settings", tags=["settings"])
monitoring_router = APIRouter(prefix="/monitoring", tags=["monitoring"])
setup_router = APIRouter(prefix="/setup", tags=["setup"])


class FeatureUpdate(BaseModel):
    enabled: bool


@features_router.get("/features")
def list_features(principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    current = get_features(db, principal.tenant_id)
    return {"features": [
        {"key": key, "enabled": current[key], "default": FEATURE_DEFAULTS[key]}
        for key in sorted(FEATURE_DEFAULTS)
    ]}


@features_router.put("/features/{key}")
def update_feature(key: str, payload: FeatureUpdate,
                   principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    if key not in FEATURE_DEFAULTS:
        raise HTTPException(status_code=404, detail="Unknown feature")
    ensure_tenant(db, principal.tenant_id)
    set_feature(db, principal.tenant_id, key, payload.enabled)
    record_audit_event(db, principal.tenant_id, "feature.updated", "feature", key,
                       {"enabled": payload.enabled})
    db.commit()
    return {"key": key, "enabled": payload.enabled}


class LanguageUpdate(BaseModel):
    language: str


@features_router.get("/language")
def read_language(principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    return {"language": get_language(db, principal.tenant_id)}


@features_router.put("/language")
def update_language(payload: LanguageUpdate,
                    principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    ensure_tenant(db, principal.tenant_id)
    try:
        language = set_language(db, principal.tenant_id, payload.language)
    except UnsupportedLanguage:
        raise HTTPException(status_code=422, detail="Unsupported language")
    record_audit_event(db, principal.tenant_id, "settings.language_updated", "setting", "language",
                       {"language": language})
    db.commit()
    return {"language": language}


@monitoring_router.get("/summary")
def monitoring_summary(principal: TenantPrincipal = Depends(get_tenant_principal),
                       db: Session = Depends(get_db)):
    tenant = principal.tenant_id
    deliveries = _count_by_status(db, WebhookDelivery, tenant)
    connectors = _count_by_status(db, ConnectorAccount, tenant)
    jobs = _count_by_status(db, AnalysisJob, tenant)
    alerts = []
    if get_features(db, tenant)["monitoring_alerts"]:
        if deliveries.get("failed", 0):
            alerts.append({"code": "webhook_deliveries_failed", "count": deliveries["failed"]})
        if connectors.get("failed", 0):
            alerts.append({"code": "connector_failed", "count": connectors["failed"]})
        if jobs.get("failed", 0):
            alerts.append({"code": "analysis_jobs_failed", "count": jobs["failed"]})
    return {"webhook_deliveries": deliveries, "connectors": connectors,
            "analysis_jobs": jobs, "alerts": alerts}


def _count_by_status(db: Session, model, tenant_id: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for status, in db.query(model.status).filter(model.tenant_id == tenant_id).all():
        counts[str(status)] = counts.get(str(status), 0) + 1
    return counts


@setup_router.get("/status")
def setup_status(principal: TenantPrincipal = Depends(get_tenant_principal),
                 db: Session = Depends(get_db)):
    """What is set up for this owner and what still needs the owner. Reads only."""
    tenant = principal.tenant_id
    has_branches = db.query(BusinessBranch.id).filter_by(tenant_id=tenant).first() is not None
    has_feedback = db.query(Feedback.id).filter_by(tenant_id=tenant).first() is not None
    connected = [row.provider for row in db.query(ConnectorAccount).filter_by(tenant_id=tenant, status="connected").all()]
    ready = sorted(ready_providers(db, tenant))
    features = get_features(db, tenant)
    has_products = db.query(BusinessProduct.id).filter_by(tenant_id=tenant).first() is not None
    has_language = db.query(TenantSetting.id).filter_by(tenant_id=tenant, key="language").first() is not None
    ai_decided = (db.query(TenantAISettings.tenant_id).filter_by(tenant_id=tenant).first() is not None
                  or db.query(TenantSetting.id).filter_by(tenant_id=tenant, key="ai_provider_choice").first() is not None)
    has_experiment = db.query(Issue.id).filter_by(tenant_id=tenant).first() is not None
    steps = [
        {"key": "language", "done": has_language},
        {"key": "branches", "done": has_branches},
        {"key": "products", "done": has_products},
        {"key": "feedback_imported", "done": has_feedback},
        {"key": "connector_ready", "done": bool(ready)},
        {"key": "connector_connected", "done": bool(connected)},
        {"key": "sync_enabled", "done": features["connectors_sync"]},
        {"key": "ai_consent", "done": ai_decided},
        {"key": "first_experiment", "done": has_experiment},
    ]
    owner_actions = [step["key"] for step in steps if not step["done"]]
    return {"steps": steps, "connected_connectors": sorted(connected),
            "ready_connectors": ready, "owner_actions": owner_actions}
