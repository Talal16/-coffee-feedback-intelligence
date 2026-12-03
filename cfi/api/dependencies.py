import hmac
from dataclasses import dataclass
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from cfi.core.config import get_settings

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TenantPrincipal:
    tenant_id: str


def get_tenant_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> TenantPrincipal:
    settings = get_settings()
    if credentials is None:
        raise HTTPException(status_code=401, detail="Bearer API key required")
    # Format: tenant_id=secret; configure only in the customer's own deployment.
    entries = [x.strip() for x in settings.cfi_tenant_api_keys.split(",") if "=" in x]
    for entry in entries:
        tenant_id, secret = entry.split("=", 1)
        if hmac.compare_digest(credentials.credentials, secret):
            return TenantPrincipal(tenant_id=tenant_id)
    if settings.app_env == "development" and hmac.compare_digest(credentials.credentials, "dev-tenant-key"):
        return TenantPrincipal(tenant_id="local-dev")
    raise HTTPException(status_code=401, detail="Invalid API key")
