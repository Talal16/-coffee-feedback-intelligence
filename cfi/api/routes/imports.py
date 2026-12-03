import csv
from io import StringIO
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch

router = APIRouter(prefix="/imports", tags=["imports"])
MAX_IMPORT_BYTES = 5 * 1024 * 1024


@router.post("/csv")
async def import_csv(file: UploadFile = File(...), permissions_verified: bool = False,
                     principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    if not permissions_verified:
        raise HTTPException(status_code=403, detail="Confirm you are authorized to import this file")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV file")
    raw_bytes = await file.read(MAX_IMPORT_BYTES + 1)
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 5 MB limit")
    try:
        text = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV header row is required")
        records = []
        for row in reader:
            records.append({
                "external_id": row.get("external_id") or None,
                "rating": int(row["rating"]) if row.get("rating", "").strip() else None,
                "text": row.get("text", ""),
                "branch_id": row.get("branch_id") or None,
                "product_id": row.get("product_id") or None,
                "occurred_at": row.get("occurred_at") or None,
            })
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid CSV: {exc}") from exc
    run, accepted, failed = collect_feedback_batch(
        db, principal.tenant_id, "csv", records, permissions_verified=True
    )
    return {"run_id": run.id, "status": run.status, "records_collected": accepted,
            "records_failed": failed, "analysis_status": "pending"}
