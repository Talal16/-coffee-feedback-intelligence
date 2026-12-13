"""Start the API and dashboard, then run the Playwright E2E. Used by CI and local runs.

Uses a throwaway SQLite file and a test key. No real customer data and no external calls.
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "apps" / "dashboard"
API_PORT = 8000
WEB_PORT = 5173
PORTAL_PORT = 5174
KEY = "e2e-test-key"


def wait_for(url: str, timeout: int = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"Timed out waiting for {url}")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="cfi-e2e-"))
    db_url = f"sqlite:///{(tmp / 'e2e.db').as_posix()}"
    env = {
        **os.environ,
        "DATABASE_URL": db_url,
        "CFI_TENANT_API_KEYS": f"e2e={KEY}",
        "CFI_CORS_ORIGINS": f"http://localhost:{WEB_PORT},http://localhost:{PORTAL_PORT}",
        "CFI_CUSTOMER_PORTAL_BASE_URL": f"http://localhost:{PORTAL_PORT}",
        "CFI_E2E_KEY": KEY,
        "CFI_SESSION_SECRET": "e2e-only-session-secret-not-used-anywhere-else",
        "E2E_PYTHON": sys.executable,
    }
    procs = []
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
        api = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)],
            cwd=ROOT, env=env)
        procs.append(api)
        wait_for(f"http://localhost:{API_PORT}/api/v1/health")

        web_env = {**env, "VITE_CFI_API_URL": f"http://localhost:{API_PORT}/api/v1"}
        subprocess.run(["npm", "run", "build"], cwd=DASH, env=web_env, check=True, shell=os.name == "nt")
        web = subprocess.Popen(
            ["npx", "vite", "preview", "--host", "localhost", "--port", str(WEB_PORT), "--strictPort"],
            cwd=DASH, env=web_env, shell=os.name == "nt")
        procs.append(web)
        wait_for(f"http://localhost:{WEB_PORT}/")

        portal_dir = ROOT / "apps" / "customer-portal"
        subprocess.run(["npm", "run", "build"], cwd=portal_dir, env=web_env, check=True, shell=os.name == "nt")
        portal = subprocess.Popen(
            ["npx", "vite", "preview", "--host", "localhost", "--port", str(PORTAL_PORT), "--strictPort"],
            cwd=portal_dir, env=web_env, shell=os.name == "nt")
        procs.append(portal)
        wait_for(f"http://localhost:{PORTAL_PORT}/")

        result = subprocess.run(["npx", "playwright", "test"], cwd=DASH, env=env, shell=os.name == "nt")
        return result.returncode
    finally:
        for proc in procs:
            if os.name == "nt":
                # npx and uvicorn spawn children; kill the whole tree so ports are freed.
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.terminate()


if __name__ == "__main__":
    sys.exit(main())
