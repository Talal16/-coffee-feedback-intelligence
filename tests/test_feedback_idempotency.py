from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback
from cfi.db.session import get_db


def test_feedback_create_is_idempotent_for_stable_external_id():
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
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("tenant-idempotency")
    payload = {
        "source": "pos",
        "external_id": "receipt-review-100",
        "rating": 5,
        "text": "Great coffee",
    }
    try:
        with TestClient(app) as client:
            first = client.post("/api/v1/feedback", json=payload)
            retry = client.post("/api/v1/feedback", json=payload)
            assert first.status_code == 201
            assert first.json()["status"] == "accepted"
            assert retry.status_code == 201
            assert retry.json()["status"] == "already_received"
            assert db.query(Feedback).filter_by(tenant_id="tenant-idempotency").count() == 1
    finally:
        app.dependency_overrides.clear()
        db.close()
