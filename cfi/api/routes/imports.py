import csv
from datetime import datetime
from io import BytesIO, StringIO

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch

router = APIRouter(prefix="/imports", tags=["imports"])
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_RECORDS = 10000
REQUIRED_HEADERS = {"rating", "text"}
OPTIONAL_HEADERS = {"external_id", "branch_id", "product_id", "occurred_at"}


def _import_result(run, records, accepted, failed):
    return {
        "run_id": run.id,
        "status": run.status,
        "records_received": len(records),
        "records_collected": accepted,
        "records_failed": failed,
        "records_duplicate": run.manifest.get("records_duplicate", 0),
        "analysis_status": "pending",
    }


@router.post("/csv")
async def import_csv(
    file: UploadFile = File(...),
    permissions_verified: bool = False,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if not permissions_verified:
        raise HTTPException(status_code=403, detail="Confirm you are authorized to import this file")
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
    return _import_result(run, records, accepted, failed)


@router.post("/xlsx")
async def import_xlsx(
    file: UploadFile = File(...),
    permissions_verified: bool = False,
    principal: TenantPrincipal = Depends(get_tenant_principal),
    db: Session = Depends(get_db),
):
    if not permissions_verified:
        raise HTTPException(status_code=403, detail="Confirm you are authorized to import this file")
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=415, detail="Upload an .xlsx workbook; macro-enabled files are not accepted")

    raw_bytes = await file.read(MAX_IMPORT_BYTES + 1)
    await file.close()
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Workbook exceeds the 5 MB limit")

    workbook = None
    try:
        workbook = load_workbook(
            BytesIO(raw_bytes), read_only=True, data_only=False, keep_links=False
        )
        if not workbook.worksheets:
            raise ValueError("Workbook has no worksheets")
        sheet = workbook.worksheets[0]
        if sheet.max_row is None or sheet.max_row > MAX_IMPORT_RECORDS + 1:
            raise ValueError(f"Workbook exceeds the {MAX_IMPORT_RECORDS} record limit")
        if sheet.max_column is None or sheet.max_column > 30:
            raise ValueError("Workbook exceeds the 30-column limit")

        rows = sheet.iter_rows(values_only=False)
        header_cells = next(rows, None)
        if not header_cells:
            raise ValueError("Workbook header row is required")
        headers = [str(cell.value).strip() if cell.value is not None else "" for cell in header_cells]
        if len(headers) != len(set(headers)):
            raise ValueError("Workbook contains duplicate column names")
        header_set = set(headers)
        if not REQUIRED_HEADERS.issubset(header_set):
            missing = ", ".join(sorted(REQUIRED_HEADERS - header_set))
            raise ValueError(f"Missing required columns: {missing}")
        unknown = header_set - REQUIRED_HEADERS - OPTIONAL_HEADERS - {""}
        if unknown:
            raise ValueError("Workbook contains unsupported columns")

        records = []
        for row_number, cells in enumerate(rows, start=2):
            if all(cell.value is None for cell in cells):
                continue
            if any(cell.data_type == "f" for cell in cells):
                raise ValueError(f"Formula cells are not accepted (row {row_number})")
            values = {
                header: cell.value
                for header, cell in zip(headers, cells)
                if header
            }
            rating_value = values.get("rating")
            if rating_value is None or rating_value == "":
                rating = None
            elif isinstance(rating_value, bool):
                raise ValueError(f"Invalid rating at row {row_number}")
            elif isinstance(rating_value, (int, float)) and float(rating_value).is_integer():
                rating = int(rating_value)
            else:
                try:
                    rating = int(str(rating_value).strip())
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid rating at row {row_number}") from exc

            occurred = values.get("occurred_at")
            if isinstance(occurred, datetime):
                occurred = occurred.isoformat()
            elif occurred is not None:
                occurred = str(occurred).strip() or None

            records.append({
                "external_id": str(values.get("external_id")).strip() if values.get("external_id") is not None else None,
                "rating": rating,
                "text": values.get("text") or "",
                "branch_id": str(values.get("branch_id")).strip() if values.get("branch_id") is not None else None,
                "product_id": str(values.get("product_id")).strip() if values.get("product_id") is not None else None,
                "occurred_at": occurred,
            })
            if len(records) > MAX_IMPORT_RECORDS:
                raise ValueError(f"Workbook exceeds the {MAX_IMPORT_RECORDS} record limit")
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid workbook: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Workbook could not be safely parsed") from exc
    finally:
        if workbook is not None:
            workbook.close()

    run, accepted, failed = collect_feedback_batch(
        db, principal.tenant_id, "xlsx", records, permissions_verified=True
    )
    return _import_result(run, records, accepted, failed)
