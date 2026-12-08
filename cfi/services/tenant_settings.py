"""Per-owner text settings. Only supported languages are accepted for the dashboard language."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import TenantSetting

SUPPORTED_LANGUAGES = ("en", "ar")
DEFAULT_LANGUAGE = "en"
LANGUAGE_KEY = "language"


class UnsupportedLanguage(ValueError):
    pass


def get_language(db: Session, tenant_id: str) -> str:
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=LANGUAGE_KEY).one_or_none()
    if row is None or row.value not in SUPPORTED_LANGUAGES:
        return DEFAULT_LANGUAGE
    return row.value


def set_language(db: Session, tenant_id: str, language: str) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise UnsupportedLanguage(language)
    row = db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=LANGUAGE_KEY).one_or_none()
    if row is None:
        row = TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=LANGUAGE_KEY, value=language)
        db.add(row)
    row.value = language
    row.updated_at = datetime.now(timezone.utc)
    return language
