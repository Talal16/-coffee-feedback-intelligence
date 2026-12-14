"""One command for the synthetic demo: fresh database, seed the whole loop, start every app.

    python scripts/demo.py              # seed + API + dashboard + customer PWA + staff PWA
    python scripts/demo.py --seed-only  # seed and print the logins, start nothing

Local only. Uses a throwaway SQLite file in .demo/ (recreated on every run) unless DATABASE_URL is set,
in which case the database must not already hold the demo tenant. Writes the demo logins and the QR posters
to .demo/ (git-ignored). No external calls, no real data. See docs/DEMO.md for the filming script.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".demo"
API_PORT, DASH_PORT, PORTAL_PORT, STAFF_PORT = 8000, 5173, 5174, 5175
APPS = (("dashboard", DASH_PORT), ("customer-portal", PORTAL_PORT), ("staff-pwa", STAFF_PORT))


def demo_env() -> dict:
    env = dict(os.environ)
    if not env.get("DATABASE_URL"):
        OUT.mkdir(exist_ok=True)
        db_file = OUT / "demo.db"
        if db_file.exists():
            db_file.unlink()
        env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env.setdefault("APP_ENV", "development")
    env["CFI_CUSTOMER_PORTAL_BASE_URL"] = f"http://localhost:{PORTAL_PORT}"
    env["CFI_DASHBOARD_BASE_URL"] = f"http://localhost:{DASH_PORT}"
    env["CFI_CORS_ORIGINS"] = ",".join(f"http://localhost:{p},http://127.0.0.1:{p}" for _, p in APPS)
    env["VITE_CFI_API_URL"] = f"http://localhost:{API_PORT}/api/v1"
    return env


def run_seed(env: dict) -> dict:
    """Migrate and seed in a child process so the settings pick up this DATABASE_URL."""
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    code = (
        "import json,sys;"
        "from cfi.db.session import SessionLocal;"
        "from cfi.services import demo_seed;"
        "db=SessionLocal();r=demo_seed.seed(db);"
        "from cfi.services import branding;"
        "from pathlib import Path;out=Path(sys.argv[1]);"
        "[(out/f'poster-{b}-a4.pdf').write_bytes(branding.poster_bytes("
        "f'http://localhost:5174/q/{t}', r.logo_png, 'a4', 'pdf')[0]) for b,t in r.qr_tokens.items()];"
        "[(out/f'poster-{b}-share.png').write_bytes(branding.poster_bytes("
        "f'http://localhost:5174/q/{t}', r.logo_png, 'share', 'png')[0]) for b,t in r.qr_tokens.items()];"
        "print(json.dumps({'keys':r.keys,'qr':r.qr_tokens,'case':r.follow_case_id,'receipt':r.follow_receipt,"
        "'issues':r.issues,'measurement':{b:m['status'] for b,m in r.measurement.items()},"
        "'feedback':r.feedback_count}))"
    )
    OUT.mkdir(exist_ok=True)
    done = subprocess.run([sys.executable, "-c", code, str(OUT)], cwd=ROOT, env=env, check=True,
                          capture_output=True, text=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


def write_logins(data: dict) -> str:
    portal = f"http://localhost:{PORTAL_PORT}/q/{data['qr']['zamalek']}"
    lines = [
        "CFI synthetic demo - local only. Keys are throwaway and die with .demo/demo.db.",
        "",
        f"Dashboard        http://localhost:{DASH_PORT}",
        f"  owner key          {data['keys']['owner']}",
        f"  branch manager key {data['keys']['branch_manager']}",
        f"Staff PWA        http://localhost:{STAFF_PORT}",
        f"  staff key          {data['keys']['staff']}",
        f"Customer PWA     {portal}",
        f"  follow the fixed complaint: {portal}#follow={data['case']}.{data['receipt']}",
        f"Maadi QR         http://localhost:{PORTAL_PORT}/q/{data['qr']['maadi']}",
        f"Posters          {OUT / 'poster-zamalek-a4.pdf'} (and -maadi, -share.png)",
        "",
        f"Feedback rows: {data['feedback']} | before/after: {data['measurement']}",
        f"Actions: {data['issues']}",
    ]
    text = "\n".join(lines)
    (OUT / "logins.txt").write_text(text + "\n", encoding="utf-8")
    return text


def wait_for(url: str, timeout: int = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"Timed out waiting for {url}")


def start_apps(env: dict) -> list[subprocess.Popen]:
    shell = os.name == "nt"
    procs = [subprocess.Popen([sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1",
                               "--port", str(API_PORT)], cwd=ROOT, env=env)]
    wait_for(f"http://127.0.0.1:{API_PORT}/api/v1/health")
    for app, port in APPS:
        app_dir = ROOT / "apps" / app
        if not (app_dir / "node_modules").exists():
            subprocess.run(["npm", "ci"], cwd=app_dir, check=True, shell=shell)
        procs.append(subprocess.Popen(["npx", "vite", "--host", "localhost", "--port", str(port), "--strictPort"],
                                      cwd=app_dir, env=env, shell=shell))
    for _, port in APPS:
        wait_for(f"http://localhost:{port}/")
    return procs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed-only", action="store_true", help="seed and print the logins, start nothing")
    args = parser.parse_args()
    env = demo_env()
    data = run_seed(env)
    print(write_logins(data))
    if args.seed_only:
        return 0
    procs = start_apps(env)
    print("\nAll apps are up. Follow docs/DEMO.md. Press Ctrl+C to stop.")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in procs:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
