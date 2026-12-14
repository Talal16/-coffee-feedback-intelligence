"""The owner picks the AI provider during setup. Builds on the consent from #76 (cfi/services/ai_consent.py).

Three kinds of choice:
- none: the free deterministic baseline. Nothing leaves CFI. The default.
- free (Gemini free tier): connects directly once the owner reads the #76 warning and consents.
- paid (Claude, OpenAI): needs the same consent AND a separate, explicit approval of paid usage, because the
  provider bills the owner's own account. Without that approval no paid call is made.

Keys never come from here: they stay in the deployment's secret store. A choice for a provider whose key is
not set yet is saved and reported as waiting for the key.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cfi.ai.provider import is_configured
from cfi.core.config import Settings
from cfi.db.models import TenantSetting
from cfi.services.ai_consent import consent_state, set_consent

CHOICE_KEY = "ai_provider_choice"
PAID_KEY = "ai_paid_approval"
PAID_NOTICE_VERSION = "v1"

CATALOG = {
    "none": {"tier": "free", "external": False, "env_key": None,
             "label_en": "No external AI (free baseline)", "label_ar": "بدون ذكاء اصطناعي خارجي (التحليل الأساسي المجاني)",
             "note_en": "Counts, ratings and frequent words, computed inside CFI. Nothing leaves your system.",
             "note_ar": "أرقام وتقييمات وكلمات متكررة تُحسب داخل CFI. لا يخرج أي شيء من نظامك."},
    "gemini": {"tier": "free", "external": True, "env_key": "GEMINI_API_KEY",
               "label_en": "Google Gemini (free tier)", "label_ar": "Google Gemini (الباقة المجانية)",
               "note_en": "Free tier with your own key. The free tier may use your data to improve Google's models.",
               "note_ar": "باقة مجانية بمفتاحك. الباقة المجانية قد تستخدم بياناتك لتحسين نماذج Google."},
    "anthropic": {"tier": "paid", "external": True, "env_key": "ANTHROPIC_API_KEY",
                  "label_en": "Claude by Anthropic (paid)", "label_ar": "Claude من Anthropic (مدفوع)",
                  "note_en": "Billed per use to your own Anthropic account.",
                  "note_ar": "بيتحاسب حسب الاستخدام على حساب Anthropic بتاعك."},
    "openai": {"tier": "paid", "external": True, "env_key": "OPENAI_API_KEY",
               "label_en": "OpenAI (paid)", "label_ar": "OpenAI (مدفوع)",
               "note_en": "Billed per use to your own OpenAI account.",
               "note_ar": "بيتحاسب حسب الاستخدام على حساب OpenAI بتاعك."},
}

PAID_NOTICE_EN = (
    "This provider charges per use. Every question or analysis you run is billed to your own provider account, "
    "not to CFI. Set a spending limit with the provider. CFI also caps requests per day (AI governance)."
)
PAID_NOTICE_AR = (
    "المزود ده بيحاسب على كل استخدام. كل سؤال أو تحليل بيتحسب على حسابك عند المزود، مش على CFI. "
    "حط حد للصرف عند المزود. وCFI كمان بيحدد عدد الطلبات في اليوم."
)


class ChoiceError(Exception):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _get(db: Session, tenant_id: str, key: str) -> TenantSetting | None:
    return db.query(TenantSetting).filter_by(tenant_id=tenant_id, key=key).one_or_none()


def _put(db: Session, tenant_id: str, key: str, value: str) -> None:
    row = _get(db, tenant_id, key)
    if row is None:
        try:
            with db.begin_nested():
                row = TenantSetting(id=str(uuid4()), tenant_id=tenant_id, key=key, value=value)
                db.add(row)
                db.flush()
            return
        except IntegrityError:
            row = _get(db, tenant_id, key)
    row.value = value
    row.updated_at = datetime.now(timezone.utc)


def paid_approved(db: Session, tenant_id: str, provider: str) -> bool:
    row = _get(db, tenant_id, PAID_KEY)
    return bool(row and row.value == f"{provider}:{PAID_NOTICE_VERSION}")


def state(db: Session, tenant_id: str, settings: Settings) -> dict:
    row = _get(db, tenant_id, CHOICE_KEY)
    choice = row.value if row and row.value in CATALOG else None
    consent = consent_state(db, tenant_id)
    options = []
    for name, meta in CATALOG.items():
        options.append({"id": name, "tier": meta["tier"], "external": meta["external"],
                        "label_en": meta["label_en"], "label_ar": meta["label_ar"],
                        "note_en": meta["note_en"], "note_ar": meta["note_ar"],
                        "configured": True if name == "none" else is_configured(name, settings),
                        "env_key": meta["env_key"]})
    status = "not_chosen"
    if choice == "none":
        status = "ready"
    elif choice:
        if consent["provider"] != choice:
            status = "needs_consent"
        elif CATALOG[choice]["tier"] == "paid" and not paid_approved(db, tenant_id, choice):
            status = "needs_paid_approval"
        elif not is_configured(choice, settings):
            status = "waiting_for_key"
        elif not settings.cfi_external_ai_enabled:
            status = "disabled_by_deployment"
        else:
            status = "ready"
    return {"choice": choice, "status": status, "options": options,
            "consented_provider": consent["provider"],
            "warning_version": consent["warning_version"],
            "warning_en": consent["warning_en"], "warning_ar": consent["warning_ar"],
            "paid_notice_en": PAID_NOTICE_EN, "paid_notice_ar": PAID_NOTICE_AR,
            "paid_notice_version": PAID_NOTICE_VERSION,
            "external_ai_enabled": settings.cfi_external_ai_enabled}


def choose(db: Session, tenant_id: str, provider: str, consent: bool, approve_paid: bool) -> None:
    """Save the owner's choice. Raises ChoiceError when the needed consent or paid approval is missing."""
    meta = CATALOG.get(provider)
    if meta is None:
        raise ChoiceError("unsupported_provider")
    if provider == "none":
        set_consent(db, tenant_id, None)
        _put(db, tenant_id, PAID_KEY, "none")
        _put(db, tenant_id, CHOICE_KEY, "none")
        return
    if not consent:
        raise ChoiceError("consent_required", 409)
    if meta["tier"] == "paid" and not approve_paid:
        raise ChoiceError("paid_approval_required", 409)
    set_consent(db, tenant_id, provider)
    _put(db, tenant_id, PAID_KEY, f"{provider}:{PAID_NOTICE_VERSION}" if meta["tier"] == "paid" else "none")
    _put(db, tenant_id, CHOICE_KEY, provider)


def require_usable(db: Session, tenant_id: str, provider: str) -> None:
    """Gate for any external call: consent to this provider, plus paid approval for a paid one."""
    if consent_state(db, tenant_id)["provider"] != provider:
        raise PermissionError("external_ai_consent_required")
    if CATALOG.get(provider, {}).get("tier") == "paid" and not paid_approved(db, tenant_id, provider):
        raise PermissionError("paid_ai_approval_required")
