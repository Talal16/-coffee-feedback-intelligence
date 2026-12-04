from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db
from cfi.services.collection import collect_feedback_batch


def test_issue_evidence_must_belong_to_authenticated_tenant():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    collect_feedback_batch(
        db, "evidence-owner", "csv",
        [{"external_id": "evidence-1", "rating": 1, "text": "Bad service"}], True,
    )
    from cfi.db.models import Feedback
    evidence_id = db.query(Feedback.id).filter_by(tenant_id="evidence-owner").scalar()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("other-tenant")
    try:
        with TestClient(app) as client:
            denied = client.post(
                "/api/v1/issues",
                json={"title": "Investigate service", "evidence_ids": [evidence_id]},
            )
            assert denied.status_code == 422

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("evidence-owner")
            accepted = client.post(
                "/api/v1/issues",
                json={"title": "Investigate service", "evidence_ids": [evidence_id]},
            )
            assert accepted.status_code == 201
            assert accepted.json()["evidence_ids"] == [evidence_id]
    finally:
        app.dependency_overrides.clear()
        db.close()
