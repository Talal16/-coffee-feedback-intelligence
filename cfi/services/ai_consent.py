"""Explicit owner consent before any business data leaves for an external AI provider.

Consent is per owner, per provider, and tied to a warning version. If the warning text changes,
bump WARNING_VERSION and every owner must consent again.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.ai.provider import PROVIDERS
from cfi.db.models import TenantSetting

WARNING_VERSION = "v1"
CONSENT_KEY = "external_ai_consent"

WARNING_EN = (
    "Your selected feedback, issue and analysis data will be sent to the AI provider you choose "
    "to answer questions or analyze it. Some providers' free tiers may use submitted data to "
    "improve their models. Check your provider's current terms and plan before you consent. "
    "You can withdraw consent at any time, and no data is sent without it."
)
WARNING_AR = (
    "سيتم إرسال بيانات الملاحظات والمشكلات والتحليل التي تختارها إلى مزود الذكاء الاصطناعي الذي تحدده، "
    "للإجابة عن الأسئلة أو تحليلها. قد تستخدم الباقات المجانية لبعض المزودين البيانات المرسلة لتحسين نماذجهم. "
    "راجع شروط المزود وباقتك الحالية قبل أن توافق. يمكنك سحب الموافقة في أي وقت، ولا تُرسل أي بيانات بدونها."
)


def _row(db: Session, tenant_id: str):
    return db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=CONSENT_KEY).one_or_none()


def consent_state(db: Session, tenant_id: str) -> dict:
    row = _row(db, tenant_id)
    value = row.value if row else "none"
    granted_provider = None
    if value.endswith(f":{WARNING_VERSION}"):
        candidate = value[: -len(f":{WARNING_VERSION}")]
        if candidate in PROVIDERS:
            granted_provider = candidate
    return {"provider": granted_provider, "warning_version": WARNING_VERSION,
            "warning_en": WARNING_EN, "warning_ar": WARNING_AR}


def set_consent(db: Session, tenant_id: str, provider: str | None) -> dict:
    """provider=None withdraws consent. Otherwise stores consent for that provider."""
    value = f"{provider}:{WARNING_VERSION}" if provider else "none"
    row = _row(db, tenant_id)
    if row is None:
        try:
            with db.begin_nested():
                row = TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=CONSENT_KEY, value=value)
                db.add(row)
                db.flush()
        except IntegrityError:
            row = _row(db, tenant_id)
    if row is not None:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    return consent_state(db, tenant_id)


def require_consent(db: Session, tenant_id: str, provider: str) -> None:
    """Raise PermissionError unless this owner consented to this exact provider."""
    if consent_state(db, tenant_id)["provider"] != provider:
        raise PermissionError("external_ai_consent_required")
