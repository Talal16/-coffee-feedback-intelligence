"""Per-owner feature switches. Each feature has a default; an owner's row overrides it.

Only features that the code actually checks belong here. Add a key here, then check it where
the behaviour lives (see connector_scheduler.run_due_syncs for an example).
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import TenantFeature

FEATURE_DEFAULTS: dict[str, bool] = {
    # Off until the owner has finished setup and chosen to sync connected sources.
    "connectors_sync": False,
    # On by default: show failed deliveries, failed connectors and stuck jobs in the monitoring summary.
    "monitoring_alerts": True,
}


def get_features(db: Session, tenant_id: str) -> dict[str, bool]:
    values = dict(FEATURE_DEFAULTS)
    for row in db.query(TenantFeature).filter_by(tenant_id=tenant_id).all():
        if row.key in FEATURE_DEFAULTS:
            values[row.key] = row.enabled
    return values


def feature_enabled(db: Session, tenant_id: str, key: str) -> bool:
    if key not in FEATURE_DEFAULTS:
        raise KeyError(key)
    return get_features(db, tenant_id)[key]


def set_feature(db: Session, tenant_id: str, key: str, enabled: bool) -> None:
    if key not in FEATURE_DEFAULTS:
        raise KeyError(key)
    row = db.query(TenantFeature).filter_by(tenant_id=tenant_id, key=key).one_or_none()
    if row is None:
        row = TenantFeature(id=str(uuid4()), tenant_id=tenant_id, key=key, enabled=enabled)
        db.add(row)
    row.enabled = enabled
    row.updated_at = datetime.now(timezone.utc)
