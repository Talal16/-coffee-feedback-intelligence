"""Try CFI on your own business data, on your own computer, in minutes. No Railway, no Meta, no accounts.

    python scripts/try_my_business.py --name "My Cafe" --branches "Zamalek,Maadi" --file reviews.csv
    python scripts/try_my_business.py --name "My Cafe" --file reviews.xlsx --logo logo.png --seed-only

The file is CSV or XLSX with at least the columns `rating` (1-5) and `text`. Optional columns:
`branch` (a branch name from --branches), `occurred_at` (ISO date), `source` (google, whatsapp, instagram, ...),
`url` (the public page the review came from).
The owner exports or copies their own reviews; nothing here scrapes or signs in anywhere.

Competitors (optional, after the owner has seen their own result):

    python scripts/try_my_business.py --name "My Cafe" --file reviews.csv --competitors competitors.csv \
        --confirm-competitors "First Cafe,Second Cafe"

The competitor file needs the columns `competitor` and `text`. Optional: `rating`, `kind` (opinion or feature),
`source`, `url`, `occurred_at`, and for the research itself `area`, `type`, `price_level`, `reason`, `evidence_url`,
`link`. Only the competitors the owner said yes to go in --confirm-competitors. The others stay suggestions, and
opinions about them are not loaded. None of it mixes with the owner's own feedback.

Everything stays local: a SQLite file in .tryout/ (git-ignored), recreated on every run. The run takes the data
through the same services the hosted platform uses: collection -> quality -> analysis. It then opens the dashboard
with the owner's real insights, a QR poster per branch with the owner's logo, the customer app and the staff app.
Rafiq (the agent in chat) then reads the insights and proposes actions for the owner to approve.
When the owner likes what they see, Rafiq offers to put it online (Railway) so staff and customers can use it.
"""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import demo  # noqa: E402  (reuses the local app runner)

OUT = ROOT / ".tryout"
TENANT_ID = "tryout-local"


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "branch-" + hashlib.sha1(name.encode()).hexdigest()[:6]


def read_rows(path: Path) -> list[dict]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        sheet = load_workbook(path, read_only=True).active
        values = list(sheet.iter_rows(values_only=True))
        head = [str(h or "").strip().lower() for h in values[0]]
        return [dict(zip(head, row)) for row in values[1:]]
    text = path.read_bytes().decode("utf-8-sig")
    return [{(k or "").strip().lower(): v for k, v in r.items()} for r in csv.DictReader(StringIO(text))]


def to_records(rows: list[dict], branch_ids: dict[str, str]) -> dict[str, list[dict]]:
    by_source: dict[str, list[dict]] = {}
    skipped = 0
    for i, row in enumerate(rows):
        text = str(row.get("text") or "").strip()
        try:
            rating = int(float(row.get("rating"))) if row.get("rating") not in (None, "") else None
        except (TypeError, ValueError):
            rating = None
        if not text and rating is None:
            skipped += 1
            continue
        rec = {"text": text[:5000], "external_id": f"TRYOUT-{i}"}
        if rating is not None and 1 <= rating <= 5:
            rec["rating"] = rating
        branch = str(row.get("branch") or row.get("branch_id") or "").strip()
        if branch:
            rec["branch_id"] = branch_ids.get(branch) or branch_ids.get(slug(branch)) or slug(branch)
        if row.get("occurred_at"):
            rec["occurred_at"] = str(row["occurred_at"])
        if row.get("url"):
            rec["source_url"] = str(row["url"])[:500]
        source = str(row.get("source") or "owner_upload").strip().lower()[:80] or "owner_upload"
        by_source.setdefault(source, []).append(rec)
    if skipped:
        print(f"Skipped {skipped} empty rows.")
    return by_source


SEED = r"""
import hashlib, json, secrets, sys
from pathlib import Path
from uuid import uuid4
from cfi.db.session import SessionLocal
from cfi.db.models import APIKey, AnalysisRun, BusinessBranch, QRTarget, Tenant
from cfi.services import branding
from cfi.services.analysis import analyze_validated_feedback
from cfi.services.collection import collect_feedback_batch
from cfi.services.quality import validate_pending_feedback
from cfi.services.tenant_settings import set_language

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(sys.argv[2])
db = SessionLocal()
tid = cfg["tenant_id"]
db.add(Tenant(id=tid, name=cfg["name"], business_type=cfg["type"], country="EG"))
db.flush()
set_language(db, tid, cfg["language"])
for bid, bname in cfg["branches"].items():
    db.add(BusinessBranch(id=bid, tenant_id=tid, name=bname, address=""))
keys = {}
for label, role in (("owner", "owner"), ("branch_manager", "admin"), ("staff", "analyst")):
    raw = "cfi_try_" + secrets.token_urlsafe(24)
    db.add(APIKey(id=str(uuid4()), tenant_id=tid, name=f"Try {label}", key_prefix=raw[:12],
                  key_hash=hashlib.sha256(raw.encode()).hexdigest(), role=role))
    keys[label] = raw
logo_png = None
if cfg.get("logo"):
    p = Path(cfg["logo"]); raw = p.read_bytes()
    ctype = "image/svg+xml" if p.suffix.lower() == ".svg" else "image/png"
    logo_png = raw if ctype == "image/png" else None
    branding.store_logo(db, tid, p.name, ctype, raw, logo_png, "owner")
qr = {}
for bid, bname in cfg["branches"].items():
    t = QRTarget(id=str(uuid4()), token=uuid4().hex + uuid4().hex, tenant_id=tid, label=f"QR - {bname}",
                 branch_id=bid)
    db.add(t); qr[bid] = t.token
db.flush()
for source, records in cfg["records"].items():
    collect_feedback_batch(db, tid, source, records, permissions_verified=True)
validate_pending_feedback(db, tid)
result = analyze_validated_feedback(db, tid)
db.add(AnalysisRun(id=str(uuid4()), tenant_id=tid, status="completed", provider="deterministic",
                   model="baseline-v1", records_covered=result["records_covered"], result=result))
db.commit()
rivals = None
if cfg["competitors_file"] or cfg["confirmed"]:
    from cfi.services import competitor_collection
    from cfi.services.competitor_actions import suggest_actions
    from cfi.services.competitor_analysis import compare
    rows = []
    if cfg["competitors_file"]:
        p = Path(cfg["competitors_file"])
        rows = competitor_collection.parse_table(p.name, p.read_bytes())
    loaded = competitor_collection.load_research_file(db, tid, rows, cfg["confirmed"], "try-owner")
    db.commit()
    rivals = {"loaded": loaded, "comparison": compare(db, tid), "actions": suggest_actions(db, tid)}
for bid, token in qr.items():
    url = f"http://localhost:5174/q/{token}"
    (out / f"poster-{bid}-a4.pdf").write_bytes(branding.poster_bytes(url, logo_png, "a4", "pdf")[0])
    (out / f"poster-{bid}-share.png").write_bytes(branding.poster_bytes(url, logo_png, "share", "png")[0])
print(json.dumps({"keys": keys, "qr": qr, "covered": result["records_covered"], "result": result, "rivals": rivals},
                 default=str))
"""


def competitor_lines(rivals: dict) -> list[str]:
    """What Rafiq should tell the owner, including everything that was not loaded and why."""
    loaded, comparison = rivals["loaded"], rivals["comparison"]
    lines = ["", f"Competitors (public opinion, not verified fact): {OUT / 'competitors.json'}"]
    for c in comparison["competitors"]:
        note = "" if c["status"] == "ok" else f" - not enough data, needs {c['minimum_opinions']}"
        lines.append(f"  {c['name']}: {c['opinions']} opinions{note}")
    for name, result in loaded["competitors"].items():
        if result["refused_google"] or result["invalid"]:
            lines.append(f"  {name}: refused {result['refused_google']} rows from Google, {result['invalid']} unreadable")
    for name, count in loaded["not_confirmed"].items():
        lines.append(f"  Not loaded, the owner has not confirmed it: {name} ({count} rows)")
    for name in loaded["missing_reason_or_evidence"]:
        lines.append(f"  Not suggested, it needs a reason and an evidence_url: {name}")
    lines.append(f"  Suggested actions: {len(rivals['actions']['actions'])} (Competitors tab in the dashboard)")
    return lines


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Arabic names crash on Windows when the output is piped
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", required=True, help="business name")
    ap.add_argument("--type", default="cafe", help="business type, e.g. cafe, restaurant, clinic, shop")
    ap.add_argument("--branches", default="Main", help="comma-separated branch names")
    ap.add_argument("--file", action="append", required=True, help="CSV/XLSX of reviews (repeatable)")
    ap.add_argument("--logo", help="your logo, PNG or SVG (optional)")
    ap.add_argument("--competitors", help="CSV/XLSX with Rafiq's competitor research and opinions (optional)")
    ap.add_argument("--confirm-competitors", default="", help="comma-separated competitors the owner said yes to")
    ap.add_argument("--language", default="ar", choices=("ar", "en"))
    ap.add_argument("--seed-only", action="store_true", help="load and analyse, start nothing")
    args = ap.parse_args()

    names = [b.strip() for b in args.branches.split(",") if b.strip()] or ["Main"]
    branches = {slug(n): n for n in names}
    lookup = {**{n: slug(n) for n in names}, **{slug(n): slug(n) for n in names}}
    rows: list[dict] = []
    for f in args.file:
        rows += read_rows(Path(f))
    records = to_records(rows, lookup)
    if not records:
        raise SystemExit("No usable rows. The file needs at least `rating` and `text` columns.")

    OUT.mkdir(exist_ok=True)
    db_file = OUT / "tryout.db"
    try:
        db_file.unlink(missing_ok=True)
    except PermissionError:
        raise SystemExit("The earlier try-out is still running. Stop it with Ctrl+C, then run this again.") from None
    import os
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env.setdefault("APP_ENV", "development")
    env["CFI_CUSTOMER_PORTAL_BASE_URL"] = f"http://localhost:{demo.PORTAL_PORT}"
    env["CFI_DASHBOARD_BASE_URL"] = f"http://localhost:{demo.DASH_PORT}"
    env["CFI_CORS_ORIGINS"] = ",".join(f"http://localhost:{p},http://127.0.0.1:{p}" for _, p in demo.APPS)
    env["VITE_CFI_API_URL"] = f"http://localhost:{demo.API_PORT}/api/v1"

    cfg = {"tenant_id": TENANT_ID, "name": args.name, "type": args.type, "language": args.language,
           "branches": branches, "records": records,
           "competitors_file": str(Path(args.competitors).resolve()) if args.competitors else None,
           "confirmed": [n.strip() for n in args.confirm_competitors.split(",") if n.strip()],
           "logo": str(Path(args.logo).resolve()) if args.logo else None}
    cfg_file = OUT / "tryout-input.json"
    cfg_file.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    done = subprocess.run([sys.executable, "-c", SEED, str(cfg_file), str(OUT)], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        cfg_file.unlink(missing_ok=True)
        raise SystemExit("Loading your data failed:\n" + done.stderr[-3000:])
    cfg_file.unlink()  # the raw rows now live only in the local database
    data = json.loads(done.stdout.strip().splitlines()[-1])
    (OUT / "analysis.json").write_text(json.dumps(data["result"], ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"CFI try-out for {args.name} - local only, on this computer. Re-running starts fresh.",
        f"Feedback analysed: {data['covered']}   Insights: {OUT / 'analysis.json'}",
        "",
        f"Dashboard        http://localhost:{demo.DASH_PORT}",
        f"  owner key          {data['keys']['owner']}",
        f"  branch manager key {data['keys']['branch_manager']}",
        f"Staff app        http://localhost:{demo.STAFF_PORT}",
        f"  staff key          {data['keys']['staff']}",
    ]
    for bid, token in data["qr"].items():
        lines.append(f"Customer app ({branches[bid]})  http://localhost:{demo.PORTAL_PORT}/q/{token}")
        lines.append(f"  poster: {OUT / f'poster-{bid}-a4.pdf'}")
    if data["rivals"]:
        (OUT / "competitors.json").write_text(json.dumps(data["rivals"], ensure_ascii=False, indent=2), encoding="utf-8")
        lines += competitor_lines(data["rivals"])
    else:
        (OUT / "competitors.json").unlink(missing_ok=True)
    text = "\n".join(lines)
    (OUT / "logins.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.seed_only:
        return 0
    procs = demo.start_apps(env)
    print("\nAll apps are up. Rafiq will now walk you through your insights. Press Ctrl+C to stop.")
    try:
        import time
        while all(p.poll() is None for p in procs):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        import os as _os
        for proc in procs:
            if _os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
