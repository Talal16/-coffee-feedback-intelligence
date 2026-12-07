"""Owner-facing analyst coordination endpoint. Runs the deterministic Data Analysis step only."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.analyst_coordination import SUPPORTED_LANGUAGES, coordinate_analysis
from cfi.services.tenant_settings import get_language

router = APIRouter(prefix="/analysis", tags=["analysis"])


class CoordinateRequest(BaseModel):
    language: str | None = None


@router.post("/coordinate")
def coordinate(payload: CoordinateRequest,
               principal: TenantPrincipal = Depends(get_tenant_principal),
               db: Session = Depends(get_db)):
    language = payload.language or get_language(db, principal.tenant_id)
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=422, detail="Unsupported language")
    return coordinate_analysis(db, principal.tenant_id, language)
