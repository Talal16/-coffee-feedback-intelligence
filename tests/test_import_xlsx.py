from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback
from cfi.db.session import get_db


def workbook_bytes(rows):
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()


def make_test_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("xlsx-tenant")
    return TestClient(app), db


def test_xlsx_import_preserves_records_and_metadata():
    client, db = make_test_client()
    try:
        data = workbook_bytes([
            ["external_id", "rating", "text", "branch_id"],
            ["xlsx-1", 5, "Great cappuccino", "branch-1"],
        ])
        response = client.post(
            "/api/v1/imports/xlsx?permissions_verified=true",
            files={"file": ("feedback.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert response.status_code == 200
        assert response.json()["records_collected"] == 1
        row = db.query(Feedback).filter_by(tenant_id="xlsx-tenant").one()
        assert row.source == "xlsx"
        assert row.raw_payload["external_id"] == "xlsx-1"
        assert row.branch_id == "branch-1"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_xlsx_import_rejects_formulas():
    client, db = make_test_client()
    try:
        data = workbook_bytes([
            ["rating", "text"],
            [5, "=1+1"],
        ])
        response = client.post(
            "/api/v1/imports/xlsx?permissions_verified=true",
            files={"file": ("feedback.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert response.status_code == 422
        assert "Formula cells are not accepted" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
        db.close()
