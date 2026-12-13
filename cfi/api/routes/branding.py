"""Owner branding: upload, read and remove the business logo. Writes are admin/owner only (see dependencies)."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services import branding
from cfi.services.collection import ensure_tenant

router = APIRouter(prefix="/branding", tags=["branding"])

# SVG logos are served with a CSP that forbids scripts and any external fetch, even if opened directly.
SVG_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    "X-Content-Type-Options": "nosniff",
}


def logo_response(row) -> Response:
    headers = dict(SVG_HEADERS) if row.content_type == "image/svg+xml" else {"X-Content-Type-Options": "nosniff"}
    headers["ETag"] = f'"{row.sha256[:32]}"'
    return Response(content=row.data, media_type=row.content_type, headers=headers)


def _summary(db: Session, tenant_id: str) -> dict:
    row = branding.get_logo(db, tenant_id)
    raster = branding.get_logo(db, tenant_id, branding.LOGO_RASTER)
    return {
        "has_logo": row is not None,
        "content_type": row.content_type if row else None,
        "size_bytes": row.size_bytes if row else None,
        "updated_at": row.updated_at.isoformat() if row else None,
        "poster_ready": raster is not None,
        "max_upload_bytes": branding.MAX_UPLOAD_BYTES,
    }


async def _read_limited(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="file_too_large")
    return data


@router.get("")
def get_branding(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    return _summary(db, principal.tenant_id)


@router.put("/logo")
async def upload_logo(
    file: UploadFile = File(...),
    raster: UploadFile | None = File(default=None),
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    raw = await _read_limited(file, branding.MAX_UPLOAD_BYTES)
    raster_raw = await _read_limited(raster, branding.MAX_UPLOAD_BYTES * 2) if raster else None
    ensure_tenant(db, principal.tenant_id)
    try:
        branding.store_logo(db, principal.tenant_id, file.filename or "", file.content_type or "", raw,
                            raster_raw or None, principal.api_key_id or principal.role)
    except branding.BrandingError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.http_status, detail=exc.code)
    db.commit()
    return _summary(db, principal.tenant_id)


@router.delete("/logo")
def remove_logo(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    removed = branding.delete_logo(db, principal.tenant_id, principal.api_key_id or principal.role)
    db.commit()
    return {"removed": removed}


@router.get("/logo")
def owner_logo(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    row = branding.get_logo(db, principal.tenant_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No logo uploaded")
    return logo_response(row)
