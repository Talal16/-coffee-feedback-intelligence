"""Sync connected sources that are due, using each tenant's own database configuration.

A source is due when it is connected or failed and was last synced longer ago than the
interval. It runs only if its tenant has the connector enabled with a client id, a stored
secret, and the settings the adapter needs. Anything else is skipped with a reason.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from cfi.db.models import ConnectorAccount, ConnectorConfig
from cfi.services.connector_config import ready_providers
from cfi.services.features import feature_enabled
from cfi.services.connector_sync import sync_connected_source
from cfi.services.connectors import google_business_profile, google_sheets


def _fetch_gbp(settings: dict, token: str) -> list[dict]:
    """Read reviews only for owner-confirmed locations, each tagged with its confirmed branch.
    Reviews from a location the owner did not map are never fetched."""
    records: list[dict] = []
    for choice in settings["gbp_locations"]:
        for record in google_business_profile.fetch_reviews(choice["parent"], token):
            records.append({**record, "branch_id": choice["branch_id"]})
    return records


def _fetch_sheets(settings: dict, token: str) -> list[dict]:
    return google_sheets.fetch_rows(settings["spreadsheet_id"], settings["range"], token)


FETCHERS = {
    "google_business_profile": _fetch_gbp,
    "google_sheets": _fetch_sheets,
}
REQUIRED_SETTINGS = {
    "google_business_profile": ("gbp_locations",),
    "google_sheets": ("spreadsheet_id", "range"),
}


def due_accounts(db: Session, now: datetime, min_interval_minutes: int, limit: int,
                 tenant_id: str | None = None) -> list[ConnectorAccount]:
    cutoff = now - timedelta(minutes=min_interval_minutes)
    query = db.query(ConnectorAccount)
    if tenant_id is not None:
        query = query.filter_by(tenant_id=tenant_id, revoked_at=None)
    return (
        query
        .filter(ConnectorAccount.status.in_(("connected", "failed")))
        .filter(or_(ConnectorAccount.last_sync_at.is_(None), ConnectorAccount.last_sync_at <= cutoff))
        .order_by(ConnectorAccount.last_sync_at.asc().nullsfirst())
        .limit(limit)
        .all()
    )


def run_due_syncs(db: Session, *, now: datetime | None = None, min_interval_minutes: int = 60,
                  limit: int = 50, tenant_id: str | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    results = []
    for account in due_accounts(db, now, min_interval_minutes, limit, tenant_id):
        base = {"tenant_id": account.tenant_id, "provider": account.provider}
        if not feature_enabled(db, account.tenant_id, "connectors_sync"):
            results.append({**base, "status": "skipped", "reason": "feature_disabled"})
            continue
        if account.provider not in ready_providers(db, account.tenant_id):
            results.append({**base, "status": "skipped", "reason": "not_enabled_or_not_configured"})
            continue
        config = db.query(ConnectorConfig).filter_by(
            tenant_id=account.tenant_id, provider=account.provider).one()
        settings = dict(config.settings_json or {})
        missing = [k for k in REQUIRED_SETTINGS.get(account.provider, ()) if not settings.get(k)]
        if account.provider == "google_business_profile" and not missing and \
                settings.get("collection_authorized") is not True:
            # Connecting and choosing locations is not consent to collect; that is separate.
            results.append({**base, "status": "skipped", "reason": "collection_not_authorized"})
            continue
        if missing:
            results.append({**base, "status": "skipped", "reason": "missing_settings"})
            continue
        fetcher = FETCHERS.get(account.provider)
        if fetcher is None:
            results.append({**base, "status": "skipped", "reason": "provider_does_not_poll"})
            continue
        try:
            outcome = sync_connected_source(
                db, tenant_id=account.tenant_id, provider=account.provider,
                fetch=lambda token, f=fetcher, s=settings: f(s, token),
            )
        except ValueError:
            results.append({**base, "status": "failed", "reason": "connector_access_unavailable"})
            continue
        results.append({**base, **outcome})
    return results
