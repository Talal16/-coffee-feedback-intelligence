from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.session import get_db


def test_qr_target_must_reference_active_branch_in_same_tenant():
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
    app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("qr-tenant-a")
    try:
        with TestClient(app) as client:
            branch = client.post(
                "/api/v1/catalog/branches",
                json={"name": "Nasr City"},
            ).json()
            created = client.post(
                "/api/v1/qr/targets",
                json={"label": "Nasr City counter", "branch_id": branch["id"]},
            )
            assert created.status_code == 201

            app.dependency_overrides[get_tenant_principal] = lambda: TenantPrincipal("qr-tenant-b")
            rejected = client.post(
                "/api/v1/qr/targets",
                json={"label": "Foreign branch", "branch_id": branch["id"]},
            )
            assert rejected.status_code == 422
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_pause_and_resume_are_tenant_scoped_and_preserve_feedback():
    from cfi.db.models import BusinessBranch, Feedback

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    principal = TenantPrincipal("qr-owner")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_tenant_principal] = lambda: principal
    try:
        with TestClient(app) as client:
            root = "/api/v1/qr/targets"
            branch = client.post("/api/v1/catalog/branches", json={"name": "Test branch"}).json()
            target = client.post(root, json={"label": "Counter", "branch_id": branch["id"]}).json()
            private = f"{root}/{target['id']}"
            public = f"/api/v1/public/qr/{target['token']}"
            update = private + "/availability"

            def submit():
                return client.post(public + "/feedback", json={"rating": 4, "text": "Test only"})

            assert submit().status_code == 201
            principal = TenantPrincipal("unrelated")
            assert client.put(update, json={"active": False}).status_code == 404
            assert client.get(root + "?include_paused=true").json()["items"] == []
            for role in ("viewer", "analyst", "staff"):
                principal = TenantPrincipal("qr-owner", role)
                assert client.put(update, json={"active": False}).status_code == 403
                assert client.get(root + "?include_paused=true").status_code == 403
            principal = TenantPrincipal("qr-owner", "admin")
            assert client.put(update, json={"active": "no"}).status_code == 422
            for _ in range(2):
                assert client.put(update, json={"active": False}).json()["active"] is False
            assert client.get(root).json()["items"] == []
            assert client.get(root + "?include_paused=true").json()["items"][0]["active"] is False
            for path in (private + "/poster", private + "/image", public + "/branding"):
                assert client.get(path).status_code == 404
            assert submit().status_code == 404
            assert db.query(Feedback).filter_by(tenant_id="qr-owner").count() == 1
            principal = TenantPrincipal("qr-owner")
            row = db.get(BusinessBranch, (branch["id"], principal.tenant_id))
            row.active = False
            db.commit()
            assert client.put(update, json={"active": True}).status_code == 422
            assert submit().status_code == 404
            row.active = True
            db.commit()
            assert client.put(update, json={"active": True}).json()["active"] is True
            assert client.get(root).json()["items"][0]["feedback_url"] == target["feedback_url"]
            assert submit().status_code == 201
            assert db.query(Feedback).filter_by(tenant_id="qr-owner").count() == 2
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
