"""Prepare private staging configuration without contacting Oracle or starting services."""

import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

folder = Path(__file__).resolve().parents[1] / "deployment" / "docker"
parser = argparse.ArgumentParser()
parser.add_argument("--init", type=Path, help="New private environment file outside the repository")
args = parser.parse_args()
values = {
    "POSTGRES_PASSWORD": secrets.token_hex(32),
    "CFI_TENANT_API_KEYS": "pilot=" + secrets.token_hex(32),
    "CFI_OUTBOUND_WEBHOOK_MASTER_KEY": secrets.token_hex(32),
    "CFI_RATE_LIMIT_SECRET": secrets.token_hex(32),
    "CFI_PUBLIC_BASE_URL": "http://localhost:8000",
    "CFI_CUSTOMER_PORTAL_BASE_URL": "http://localhost:8081",
    "CFI_CORS_ORIGINS": ",".join(f"http://localhost:{p}" for p in (8080, 8081, 8082)),
    "VITE_CFI_API_URL": "http://localhost:8000/api/v1",
}
content = "".join(f"{name}={value}\n" for name, value in values.items())
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "private.env"
    file.write_text(content)
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            str(file),
            "-f",
            "docker-compose.yml",
            "-f",
            "oracle-private.yml",
            "config",
            "--format",
            "json",
        ],
        cwd=folder,
        env={"PATH": os.environ["PATH"], "HOME": str(Path.home())},
        check=True,
        stdout=subprocess.PIPE,
    )
    services = json.loads(result.stdout)["services"]
ports = {"api": 8000, "dashboard": 8080, "customer-portal": 8081, "staff": 8082}
if set(services) != set(ports) | {"migrate", "worker", "postgres"}:
    raise SystemExit("Unexpected service set")
for name, service in services.items():
    bindings = [(p["host_ip"], int(p["published"])) for p in service.get("ports", [])]
    if bindings != ([("127.0.0.1", ports[name])] if name in ports else []):
        raise SystemExit(f"Unexpected port binding for {name}")
    if name in ("migrate", "api", "worker"):
        env = service["environment"]
        for flag in ("EXTERNAL_AI", "METRICS", "GROWTH_COLLECTION", "GROWTH_JOURNEY"):
            if env[f"CFI_{flag}_ENABLED"] != "false":
                raise SystemExit("Unexpected opt-in setting")
        if env["CFI_CONNECTORS_ENABLED"] or env["CFI_CORS_ORIGINS"] != values["CFI_CORS_ORIGINS"]:
            raise SystemExit("Check origins and connectors")
    elif (
        name in ports and service["build"]["args"]["VITE_CFI_API_URL"] != values["VITE_CFI_API_URL"]
    ):
        raise SystemExit("Unexpected browser API URL")
print("PASS private Compose configuration, seven services, loopback ports and disabled opt-ins")
if args.init:
    if args.init.resolve().is_relative_to(folder.parents[1]):
        raise SystemExit("Choose a file outside the repository")
    with os.fdopen(os.open(args.init, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        out.write(content)
    print("Created private staging file. Keep it off Git and out of chat.")
