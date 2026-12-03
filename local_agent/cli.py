"""Small explicit-scope CFI CLI; never scans directories or reads secrets from files."""
import argparse
import json
import os
import sys
from pathlib import Path
import httpx


def _api() -> str:
    return os.getenv("CFI_API_URL", "http://localhost:8000/api/v1").rstrip("/")


def _key() -> str:
    key = os.getenv("CFI_TENANT_API_KEY", "")
    if not key:
        raise SystemExit("Set CFI_TENANT_API_KEY in your shell environment.")
    return key


def command_health(_args) -> int:
    response = httpx.get(f"{_api()}/health", timeout=10)
    response.raise_for_status()
    print(response.text)
    return 0


def command_import_preview(args) -> int:
    path = Path(args.file).expanduser()
    if not path.is_file() or path.suffix.lower() != ".csv":
        raise SystemExit("Select one existing CSV file explicitly.")
    import csv
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit("CSV header row is required.")
        rows = list(reader)
    print(json.dumps({"file": path.name, "columns": reader.fieldnames,
                      "records": len(rows), "preview": rows[:3]}, ensure_ascii=False, indent=2))
    return 0


def command_import_csv(args) -> int:
    if not args.confirm_permission:
        raise SystemExit("Re-run with --confirm-permission only if you are authorized to import this file.")
    path = Path(args.file).expanduser()
    if not path.is_file() or path.suffix.lower() != ".csv":
        raise SystemExit("Select one existing CSV file explicitly.")
    if path.stat().st_size > 5 * 1024 * 1024:
        raise SystemExit("CSV exceeds the 5 MB API limit.")
    with path.open("rb") as handle:
        response = httpx.post(
            f"{_api()}/imports/csv?permissions_verified=true",
            headers={"Authorization": f"Bearer {_key()}"},
            files={"file": (path.name, handle, "text/csv")},
            timeout=60,
        )
    response.raise_for_status()
    print(response.text)
    return 0


def command_support_diagnostics(_args) -> int:
    report = {
        "tool": "cfi-local-agent",
        "api_url": _api(),
        "api_key_configured": bool(os.getenv("CFI_TENANT_API_KEY")),
        "local_agent_version": "0.1.0",
        "note": "No secrets, file contents, customer feedback, or personal data are included.",
    }
    print(json.dumps(report, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cfi", description="Coffee Feedback Intelligence local tools")
    sub = parser.add_subparsers(dest="command", required=True)
    health = sub.add_parser("health", help="Check the configured CFI API")
    health.set_defaults(func=command_health)
    imp = sub.add_parser("import", help="Explicitly preview or import a CSV")
    imp_sub = imp.add_subparsers(dest="import_command", required=True)
    preview = imp_sub.add_parser("preview")
    preview.add_argument("file")
    preview.set_defaults(func=command_import_preview)
    upload = imp_sub.add_parser("csv")
    upload.add_argument("file")
    upload.add_argument("--confirm-permission", action="store_true")
    upload.set_defaults(func=command_import_csv)
    support = sub.add_parser("support", help="Create redacted local support diagnostics")
    support_sub = support.add_subparsers(dest="support_command", required=True)
    diag = support_sub.add_parser("diagnostics")
    diag.set_defaults(func=command_support_diagnostics)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        code = args.func(args)
    except httpx.HTTPError as exc:
        print(f"CFI request failed: {exc.__class__.__name__}", file=sys.stderr)
        raise SystemExit(1) from exc
    raise SystemExit(code)


if __name__ == "__main__":
    main()
