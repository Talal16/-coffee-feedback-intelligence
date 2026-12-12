"""AI provider interface and owner consent. No real provider is called: httpx.post is replaced."""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.ai import provider as prov
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Tenant
from cfi.db.session import get_db
from cfi.services.ai_consent import WARNING_VERSION, consent_state, require_consent, set_consent


def _settings(**kw):
    base = dict(gemini_api_key="g", anthropic_api_key="a", openai_api_key="o",
                gemini_model="gm", anthropic_model="am", openai_model="om")
    base.update(kw)
    return Settings(**base)


class _Resp:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self._body


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="A"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="owner")
    return db, engine


def _close(db, engine):
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_each_provider_builds_its_own_request(monkeypatch):
    calls = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls[url] = (headers, json)
        if "generativelanguage" in url:
            return _Resp({"candidates": [{"content": {"parts": [{"text": "gem"}]}}]})
        if "anthropic" in url:
            return _Resp({"content": [{"type": "text", "text": "cla"}]})
        return _Resp({"choices": [{"message": {"content": "oai"}}]})

    monkeypatch.setattr(prov.httpx, "post", fake_post)
    s = _settings()
    assert prov.complete("gemini", "sys", "usr", s) == "gem"
    assert prov.complete("anthropic", "sys", "usr", s) == "cla"
    assert prov.complete("openai", "sys", "usr", s) == "oai"

    anth_headers, anth_body = calls["https://api.anthropic.com/v1/messages"]
    assert anth_headers["x-api-key"] == "a" and anth_body["model"] == "am" and anth_body["system"] == "sys"
    assert calls["https://api.openai.com/v1/chat/completions"][1]["model"] == "om"


def test_unconfigured_or_unknown_provider_refused_without_a_call(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no network call expected")

    monkeypatch.setattr(prov.httpx, "post", boom)
    with pytest.raises(prov.AIProviderError, match="provider_not_configured"):
        prov.complete("anthropic", "s", "u", _settings(anthropic_api_key=""))
    with pytest.raises(prov.AIProviderError, match="unsupported_provider"):
        prov.complete("made-up", "s", "u", _settings())


def test_provider_failure_is_wrapped_and_carries_no_key(monkeypatch):
    def fail(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(prov.httpx, "post", fail)
    with pytest.raises(prov.AIProviderError) as info:
        prov.complete("openai", "s", "u", _settings(openai_api_key="SECRET-KEY"))
    assert "SECRET-KEY" not in str(info.value)


def test_consent_is_per_provider_and_withdrawable():
    db, engine = _db()
    try:
        assert consent_state(db, "owner-a")["provider"] is None
        with pytest.raises(PermissionError):
            require_consent(db, "owner-a", "openai")
        set_consent(db, "owner-a", "openai")
        require_consent(db, "owner-a", "openai")
        with pytest.raises(PermissionError):
            require_consent(db, "owner-a", "anthropic")
        set_consent(db, "owner-a", None)
        assert consent_state(db, "owner-a")["provider"] is None
        assert consent_state(db, "owner-a")["warning_version"] == WARNING_VERSION
    finally:
        _close(db, engine)


def test_consent_route_is_owner_only_audited_and_shows_both_warnings(monkeypatch):
    from cfi.db.models import AuditEvent
    monkeypatch.setattr("cfi.api.routes.ai_provider.get_settings", lambda: _settings())
    db, engine = _db()
    try:
        with TestClient(app) as client:
            info = client.get("/api/v1/ai/provider").json()
            assert info["consented_provider"] is None
            assert "free tiers" in info["warning_en"] and "الباقات المجانية" in info["warning_ar"]
            assert client.put("/api/v1/ai/consent", json={"provider": "unknown"}).status_code == 422

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="viewer")
            assert client.put("/api/v1/ai/consent", json={"provider": "openai"}).status_code == 403

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("owner-a", role="owner")
            ok = client.put("/api/v1/ai/consent", json={"provider": "anthropic"})
            assert ok.status_code == 200 and ok.json() == {"consented_provider": "anthropic"}
            assert db.query(AuditEvent).filter_by(action="ai.consent_updated").count() == 1
    finally:
        _close(db, engine)


def test_assistant_refuses_without_consent_and_uses_consented_provider(monkeypatch):
    import cfi.api.routes.assistant as assistant_module
    import cfi.api.routes.ai_provider  # noqa: F401
    settings = _settings(cfi_external_ai_enabled=True)
    monkeypatch.setattr(assistant_module, "get_settings", lambda: settings)
    seen = {}

    def fake_complete(provider, system, user, s):
        seen["provider"] = provider
        return "answer [x]"

    monkeypatch.setattr(assistant_module, "complete", fake_complete)
    db, engine = _db()
    try:
        from cfi.services.ai_governance import get_or_create_settings
        get_or_create_settings(db, "owner-a").enabled = True
        db.commit()
        body = {"question": "What is wrong?", "confirm_external_processing": True}
        with TestClient(app) as client:
            assert client.post("/api/v1/assistant/ask", json=body).status_code == 403
            set_consent(db, "owner-a", "gemini")
            ok = client.post("/api/v1/assistant/ask", json=body)
            assert ok.status_code == 200
            assert ok.json()["provider"] == "gemini" and seen["provider"] == "gemini"
    finally:
        _close(db, engine)
