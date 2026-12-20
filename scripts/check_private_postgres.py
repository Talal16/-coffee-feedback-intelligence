"""Run from repository root with Docker. Only the disposable loopback database is used."""

import os
import subprocess as sp
import secrets
import time
import sys

pw = secrets.token_hex(24)
os.environ["POSTGRES_PASSWORD"] = pw


def docker(*a):
    return sp.check_output(["docker", *a], text=True).strip()


cid = docker(
    "run", "--rm", "-d", "-e", "POSTGRES_PASSWORD", "-p", "127.0.0.1::5432", "postgres:16-alpine"
)
try:
    port = docker("port", cid, "5432/tcp").split(":")[-1]
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://postgres:{pw}@127.0.0.1:{port}/postgres"
    for i in range(50):
        if sp.call(["docker", "exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]) == 0:
            break
        time.sleep(0.3)
    for args in [("upgrade", "head"), ("downgrade", "-1"), ("upgrade", "head"), ("current",)]:
        sp.run([sys.executable, "-m", "alembic", *args], check=True)
    os.environ["APP_ENV"] = "production"
    token = secrets.token_hex(32)
    os.environ["CFI_TENANT_API_KEYS"] = "pilot=" + token
    os.environ["CFI_RATE_LIMIT_SECRET"] = secrets.token_hex(32)
    for _ in range(2):
        sp.run([sys.executable, "-m", "cfi.bootstrap_pilot"], check=True)
    from apps.api.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        owner = {"Authorization": "Bearer " + token}
        base = "/api/v1/"
        assert client.get(base + "health/ready").status_code == 200
        branch = client.post(base + "catalog/branches", headers=owner, json={"name": "فرع تجريبي"})
        assert branch.status_code == 201, branch.status_code
        key = client.post(
            base + "api-keys",
            headers=owner,
            json=dict(name="Shift", role="staff", branch_id=branch.json()["id"], expires_in_days=1),
        )
        assert key.status_code == 201, key.status_code
        staff = {"Authorization": "Bearer " + key.json()["api_key"]}
        assert client.get(base + "action-tasks", headers=staff).json() == []
        assert client.get(base + "dashboard/summary", headers=staff).status_code == 403
        assert (
            client.delete(base + "api-keys/" + key.json()["id"], headers=owner).status_code == 204
        )
        assert client.get(base + "action-tasks", headers=staff).status_code == 401
        print(
            "PASS disposable PostgreSQL 16, migrations, readiness, branch, issuance, isolation, revocation"
        )
finally:
    docker("stop", cid)
