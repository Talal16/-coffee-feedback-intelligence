from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.db.base import Base
from cfi.db.session import get_db


def test_readiness_reports_database_and_aggregate_queue_counts():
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
    try:
        # Readiness uses its own session factory; point it at the isolated test database.
        from cfi.api import routes
        from cfi.api.routes import health
        original = health.SessionLocal
        health.SessionLocal = lambda: db
        try:
            with TestClient(app) as client:
                response = client.get("/api/v1/health/ready")
                assert response.status_code == 200
                assert response.json()["status"] == "ready"
                assert response.json()["queue"] == {"pending": 0, "running": 0, "failed": 0}
        finally:
            health.SessionLocal = original
    finally:
        app.dependency_overrides.clear()
        db.close()
