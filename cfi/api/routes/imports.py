import csv
from io import StringIO

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch

router = APIRouter(prefix="/imports", tags=["imports"])
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_RECORDS = 10000
REQUIRED_HEADERS = {"rating", "text"}


@router.post("/csv")
async def import_csv(
    file: UploadFile = File(...),
    permissions_verified: bool = False,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if not permissions_verified:
        raise HTTPException(
            status_code=403,
            detail="Confirm you are authorized to import this file",
        )
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV file")

    raw_bytes = await file.read(MAX_IMPORT_BYTES + 1)
    await file.close()
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 5 MB limit")

    try:
        text = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(text))
        headers = {header.strip() for header in (reader.fieldnames or []) if header}
        if not headers:
            raise ValueError("CSV header row is required")
        if not REQUIRED_HEADERS.issubset(headers):
            missing = ", ".join(sorted(REQUIRED_HEADERS - headers))
            raise ValueError(f"Missing required columns: {missing}")

        records = []
        for row_number, row in enumerate(reader, start=2):
            if row_number > MAX_IMPORT_RECORDS + 1:
                raise ValueError(f"CSV exceeds the {MAX_IMPORT_RECORDS} record limit")
            normalized = {key.strip(): value for key, value in row.items() if key}
            rating_text = (normalized.get("rating") or "").strip()
            try:
                rating = int(rating_text) if rating_text else None
            except ValueError as exc:
                raise ValueError(f"Invalid rating at row {row_number}") from exc
            records.append({
                "external_id": (normalized.get("external_id") or "").strip() or None,
                "rating": rating,
                "text": normalized.get("text") or "",
                "branch_id": (normalized.get("branch_id") or "").strip() or None,
                "product_id": (normalized.get("product_id") or "").strip() or None,
                "occurred_at": (normalized.get("occurred_at") or "").strip() or None,
            })
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid CSV: {exc}") from exc

    run, accepted, failed = collect_feedback_batch(
        db, principal.tenant_id, "csv", records, permissions_verified=True
    )
    return {
        "run_id": run.id,
        "status": run.status,
        "records_received": len(records),
        "records_collected": accepted,
        "records_failed": failed,
        "records_duplicate": run.manifest.get("records_duplicate", 0),
        "analysis_status": "pending",
    }
