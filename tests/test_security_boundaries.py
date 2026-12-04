import pytest
from pydantic import ValidationError

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.core.config import Settings
from cfi.schemas.operations import IssueCreate, IssueUpdate


def test_production_auth_rejects_development_fallback(monkeypatch):
    from cfi.api import dependencies
    from fastapi.security import HTTPAuthorizationCredentials

    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: Settings(app_env="production", cfi_tenant_api_keys="tenant-a=secret-a"),
    )
    with pytest.raises(Exception) as error:
        get_tenant_principal(None, None)
    assert getattr(error.value, "status_code", None) == 401

    with pytest.raises(Exception) as error:
        get_tenant_principal(
            None,
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="dev-tenant-key")
        )
    assert getattr(error.value, "status_code", None) == 401


def test_tenant_key_maps_only_to_configured_tenant(monkeypatch):
    from cfi.api import dependencies
    from fastapi.security import HTTPAuthorizationCredentials

    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: Settings(app_env="production", cfi_tenant_api_keys="tenant-a=secret-a,tenant-b=secret-b"),
    )
    principal = get_tenant_principal(
        None,
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="secret-b")
    )
    assert principal == TenantPrincipal(tenant_id="tenant-b")


def test_issue_status_and_priority_are_constrained():
    with pytest.raises(ValidationError):
        IssueCreate(title="Broken service", priority="urgent")
    with pytest.raises(ValidationError):
        IssueUpdate(status="deleted")
    with pytest.raises(ValidationError):
        IssueUpdate(status=None)
    with pytest.raises(ValidationError):
        IssueUpdate(priority=None)
    assert IssueUpdate(status="resolved", priority="critical").status == "resolved"
