"""PostgreSQL-only inbound webhook receiver idempotency.

A signed batch replayed after a timeout must not create duplicate feedback rows, and the
receiver must report the replayed events as duplicates. Restricted to the disposable
cfi_test database, like tests/test_postgres_webhook_worker_races.py.
"""
import hashlib
import hmac
import json
import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from apps.api.main import app
from cfi.core.config import Settings
from cfi.db.base import Base
from cfi.db.models import Feedback, Tenant

POSTGRES_URL = os.getenv("CFI_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="CFI_TEST_POSTGRES_URL is required for PostgreSQL webhook receiver tests",
)
SECRET = "pg-receiver-secret"


@pytest.fixture(scope="module")
def postgres_factory():
    parsed = make_url(POSTGRES_URL)
    if parsed.get_backend_name() != "postgresql":
        pytest.fail("CFI_TEST_POSTGRES_URL must use PostgreSQL")
    if parsed.database != "cfi_test" or parsed.host not in {"localhost", "127.0.0.1", "postgres"}:
        pytest.fail("PostgreSQL receiver tests are restricted to the disposable cfi_test database")
    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


def _delete_tenant_rows(factory, tenant_id: str) -> None:
    """Remove every row for this synthetic tenant, children before parents, so the
    tenants row can be deleted regardless of which tables the receiver wrote to."""
    with factory() as db:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == "tenants":
                continue
            if "tenant_id" in table.c:
                db.execute(table.delete().where(table.c.tenant_id == tenant_id))
        db.execute(Tenant.__table__.delete().where(Tenant.__table__.c.id == tenant_id))
        db.commit()


def _sign(timestamp: int, body: bytes) -> str:
    payload = str(timestamp).encode() + b"." + body
    return hmac.new(SECRET.encode(), payload, hashlib.sha256).hexdigest()


def test_replayed_signed_batch_creates_no_duplicate_rows(postgres_factory, monkeypatch):
    tenant_id = f"pg-receiver-{uuid4().hex[:12]}"
    with postgres_factory() as db:
        db.add(Tenant(id=tenant_id, name="Synthetic PostgreSQL receiver tenant"))
        db.commit()

    monkeypatch.setattr("cfi.api.routes.webhooks.SessionLocal", postgres_factory)
    monkeypatch.setattr(
        "cfi.api.routes.webhooks.get_settings",
        lambda: Settings(cfi_webhook_secrets=f"{tenant_id}={SECRET}"),
    )
    body = json.dumps({
        "events": [
            {"external_id": "pg-evt-1", "rating": 5, "text": "synthetic-one"},
            {"external_id": "pg-evt-2", "rating": 3, "text": "synthetic-two"},
        ]
    }).encode()
    timestamp = int(time.time())
    headers = {
        "X-CFI-Timestamp": str(timestamp),
        "X-CFI-Signature": _sign(timestamp, body),
        "Content-Type": "application/json",
    }
    try:
        with TestClient(app) as client:
            path = f"/api/v1/webhooks/{tenant_id}/pos"
            first = client.post(path, content=body, headers=headers)
            replay = client.post(path, content=body, headers=headers)

        assert first.status_code == 202, first.text
        assert first.json()["records_collected"] == 2
        assert replay.status_code == 202, replay.text
        assert replay.json()["records_duplicate"] == 2
        assert replay.json()["records_collected"] == 0

        with postgres_factory() as db:
            assert db.query(Feedback).filter_by(tenant_id=tenant_id).count() == 2
    finally:
        _delete_tenant_rows(postgres_factory, tenant_id)
