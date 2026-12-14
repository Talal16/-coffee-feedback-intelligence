"""Owner picks the AI provider in setup: free baseline, free tier with consent, paid with explicit approval."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import AuditEvent, Tenant
from cfi.db.session import get_db
from cfi.services import ai_choice
from cfi.services.ai_consent import consent_state, set_consent


@pytest.fixture()
def env(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="A"))
    db.commit()
    state = {"principal": TenantPrincipal("owner-a", role="owner"),
             "settings": Settings(gemini_api_key="g", cfi_external_ai_enabled=True)}
    monkeypatch.setattr("cfi.api.routes.ai_provider.get_settings", lambda: state["settings"])
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_tenant_principal] = lambda: state["principal"]
    with TestClient(app) as client:
        yield client, db, state
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _put(client, provider, consent=False, approve_paid=False):
    return client.put("/api/v1/ai/choice", json={"provider": provider, "consent": consent,
                                                  "approve_paid": approve_paid})


def test_options_show_free_and_paid_with_both_warnings(env):
    client, _, _ = env
    data = client.get("/api/v1/ai/choice").json()
    tiers = {o["id"]: o["tier"] for o in data["options"]}
    assert tiers == {"none": "free", "gemini": "free", "anthropic": "paid", "openai": "paid"}
    assert data["status"] == "not_chosen" and data["choice"] is None
    assert data["warning_ar"] and data["warning_en"] and data["paid_notice_ar"] and data["paid_notice_en"]
    configured = {o["id"]: o["configured"] for o in data["options"]}
    assert configured == {"none": True, "gemini": True, "anthropic": False, "openai": False}


def test_free_baseline_needs_nothing_and_sends_nothing(env):
    client, db, _ = env
    data = _put(client, "none").json()
    assert data["choice"] == "none" and data["status"] == "ready" and data["consented_provider"] is None


def test_free_tier_connects_directly_after_consent(env):
    client, db, _ = env
    refused = _put(client, "gemini")
    assert refused.status_code == 409 and refused.json()["detail"] == "consent_required"
    assert consent_state(db, "owner-a")["provider"] is None
    data = _put(client, "gemini", consent=True).json()
    assert data["status"] == "ready" and data["consented_provider"] == "gemini"
    event = db.query(AuditEvent).filter_by(action="ai.provider_chosen").one()
    assert event.event_metadata["provider"] == "gemini" and event.event_metadata["paid_approved"] is False


def test_paid_provider_needs_explicit_paid_approval(env):
    client, db, state = env
    refused = _put(client, "anthropic", consent=True)
    assert refused.status_code == 409 and refused.json()["detail"] == "paid_approval_required"
    assert consent_state(db, "owner-a")["provider"] is None  # nothing stored on refusal
    data = _put(client, "anthropic", consent=True, approve_paid=True).json()
    assert data["choice"] == "anthropic" and data["status"] == "waiting_for_key"
    assert ai_choice.paid_approved(db, "owner-a", "anthropic")
    state["settings"] = Settings(anthropic_api_key="a", cfi_external_ai_enabled=True)
    assert client.get("/api/v1/ai/choice").json()["status"] == "ready"
    # Switching back to the free baseline withdraws consent and the paid approval.
    _put(client, "none")
    assert not ai_choice.paid_approved(db, "owner-a", "anthropic")
    assert consent_state(db, "owner-a")["provider"] is None


def test_only_the_owner_chooses(env):
    client, _, state = env
    state["principal"] = TenantPrincipal("owner-a", role="admin")
    assert _put(client, "none").status_code == 403
    assert _put(client, "made-up").status_code == 403
    state["principal"] = TenantPrincipal("owner-a", role="owner")
    assert _put(client, "made-up").status_code == 422


def test_setup_step_counts_the_choice(env):
    client, _, _ = env
    def ai_step():
        return next(s for s in client.get("/api/v1/setup/status").json()["steps"] if s["key"] == "ai_consent")
    assert ai_step()["done"] is False
    _put(client, "none")
    assert ai_step()["done"] is True


def test_assistant_refuses_a_paid_provider_without_paid_approval(env, monkeypatch):
    client, db, _ = env
    import cfi.api.routes.assistant as assistant_module
    monkeypatch.setattr(assistant_module, "get_settings",
                        lambda: Settings(anthropic_api_key="a", cfi_external_ai_enabled=True))
    calls = []
    monkeypatch.setattr(assistant_module, "complete", lambda *a: calls.append(a) or "answer")
    from cfi.services.ai_governance import get_or_create_settings
    get_or_create_settings(db, "owner-a").enabled = True
    set_consent(db, "owner-a", "anthropic")  # consent alone, e.g. via the older consent route
    db.commit()
    body = {"question": "What is wrong?", "confirm_external_processing": True}
    refused = client.post("/api/v1/assistant/ask", json=body)
    assert refused.status_code == 403 and "paid" in refused.json()["detail"] and calls == []
    _put(client, "anthropic", consent=True, approve_paid=True)
    assert client.post("/api/v1/assistant/ask", json=body).status_code == 200 and len(calls) == 1
