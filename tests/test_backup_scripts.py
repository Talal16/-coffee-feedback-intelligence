import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None,
    reason="Backup scripts are exercised in the Linux CI shell environment",
)

REPO_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_BYTES = b"synthetic-postgres-custom-archive"


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o700)


def _fake_tools(tmp_path: Path) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_executable(
        bin_dir / "pg_dump",
        """#!/usr/bin/env bash
set -euo pipefail
for arg in "$@"; do
  if [[ "$arg" == --file=* ]]; then
    printf '%s' 'synthetic-postgres-custom-archive' > "${arg#--file=}"
  fi
done
""",
    )
    _write_executable(
        bin_dir / "pg_restore",
        """#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == "--list" ]]; then
  archive="${@: -1}"
  grep -q 'synthetic-postgres-custom-archive' "$archive"
else
  printf '%s\\n' "$*" >> "$PG_RESTORE_LOG"
fi
""",
    )
    _write_executable(
        bin_dir / "age",
        """#!/usr/bin/env bash
set -euo pipefail
mode="$1"
shift
output=''
input=''
while (($#)); do
  case "$1" in
    --output) output="$2"; shift 2 ;;
    --recipient|--identity) shift 2 ;;
    *) input="$1"; shift ;;
  esac
done
if [[ "$mode" == "--encrypt" ]]; then
  base64 -w0 "$input" > "$output"
elif [[ "$mode" == "--decrypt" ]]; then
  base64 -d "$input" > "$output"
else
  exit 2
fi
""",
    )
    _write_executable(
        bin_dir / "rclone",
        """#!/usr/bin/env bash
set -euo pipefail
printf '%s\\n' "$*" >> "$RCLONE_LOG"
""",
    )
    identity = tmp_path / "recovery-identity.txt"
    identity.write_text("synthetic recovery identity", encoding="utf-8")
    identity.chmod(0o600)
    return bin_dir, identity


def _script_env(tmp_path: Path, bin_dir: Path) -> dict[str, str]:
    return {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "TMPDIR": str(tmp_path / "tmp"),
        "PG_RESTORE_LOG": str(tmp_path / "pg-restore.log"),
        "RCLONE_LOG": str(tmp_path / "rclone.log"),
        "DATABASE_URL": "postgresql+psycopg://synthetic-user:synthetic-secret@localhost/cfi_restore",
        "CFI_RESTORE_CONFIRM_DATABASE": "cfi_restore",
        "CFI_CONFIRM_RESTORE": "YES",
    }


def test_backup_artifact_is_encrypted_and_round_trips_to_restore(tmp_path):
    bin_dir, identity = _fake_tools(tmp_path)
    backup_dir = tmp_path / "backups"
    (tmp_path / "tmp").mkdir()
    env = _script_env(tmp_path, bin_dir)
    env.update({
        "BACKUP_DIR": str(backup_dir),
        "CFI_BACKUP_RECIPIENT": "age1syntheticrecipient",
        "CFI_BACKUP_KEY_ID": "recovery-key-2026",
        "CFI_BACKUP_REMOTE": "approved:cfi-backups",
        "CFI_CONFIRM_REMOTE_UPLOAD": "YES",
    })

    created = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/backup_postgres.sh")],
        env=env, capture_output=True, text=True, check=False,
    )

    assert created.returncode == 0, created.stderr
    backup_file = next(backup_dir.glob("*.dump.age"))
    manifest = json.loads(Path(f"{backup_file}.manifest.json").read_text(encoding="utf-8"))
    assert backup_file.read_bytes() != ARCHIVE_BYTES
    assert manifest["format"] == "postgresql-custom+age"
    assert manifest["recovery_key_id"] == "recovery-key-2026"
    assert "synthetic-secret" not in json.dumps(manifest)
    assert manifest["sha256"] == hashlib.sha256(backup_file.read_bytes()).hexdigest()
    assert not list(backup_dir.glob(".cfi-plaintext.*"))
    assert not Path(f"{backup_file}.tmp").exists()
    upload_commands = Path(env["RCLONE_LOG"]).read_text(encoding="utf-8").splitlines()
    assert len(upload_commands) == 3
    assert upload_commands[0].endswith(f"approved:cfi-backups/{backup_file.name}")
    assert upload_commands[1].endswith(f"approved:cfi-backups/{backup_file.name}.sha256")
    assert upload_commands[2].endswith(f"approved:cfi-backups/{backup_file.name}.manifest.json")

    env.update({"BACKUP_FILE": str(backup_file), "CFI_BACKUP_IDENTITY_FILE": str(identity)})
    identity.chmod(0o644)
    insecure_key = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/restore_postgres.sh")],
        env=env, capture_output=True, text=True, check=False,
    )
    assert insecure_key.returncode == 2
    assert "must not be group- or world-readable" in insecure_key.stderr
    assert not Path(env["PG_RESTORE_LOG"]).exists()

    identity.chmod(0o600)
    restored = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/restore_postgres.sh")],
        env=env, capture_output=True, text=True, check=False,
    )

    assert restored.returncode == 0, restored.stderr
    assert "--dbname=postgresql://synthetic-user:synthetic-secret@localhost/cfi_restore" in Path(
        env["PG_RESTORE_LOG"]
    ).read_text(encoding="utf-8")
    assert not list((tmp_path / "tmp").iterdir())


def test_remote_upload_requires_per_run_confirmation(tmp_path):
    bin_dir, _identity = _fake_tools(tmp_path)
    env = _script_env(tmp_path, bin_dir)
    env.update({
        "BACKUP_DIR": str(tmp_path / "backup-refused"),
        "CFI_BACKUP_RECIPIENT": "age1syntheticrecipient",
        "CFI_BACKUP_KEY_ID": "recovery-key-2026",
        "CFI_BACKUP_REMOTE": "approved:cfi-backups",
    })

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/backup_postgres.sh")],
        env=env, capture_output=True, text=True, check=False,
    )

    assert result.returncode == 2
    assert "Remote upload is disabled" in result.stderr
    assert not Path(env["BACKUP_DIR"]).exists()


def test_restore_refuses_legacy_plaintext_without_explicit_confirmation(tmp_path):
    bin_dir, _identity = _fake_tools(tmp_path)
    (tmp_path / "tmp").mkdir()
    plain_backup = tmp_path / "legacy.dump"
    plain_backup.write_bytes(ARCHIVE_BYTES)
    checksum = hashlib.sha256(ARCHIVE_BYTES).hexdigest()
    (tmp_path / "legacy.dump.sha256").write_text(
        f"{checksum}  legacy.dump\n", encoding="utf-8"
    )
    env = _script_env(tmp_path, bin_dir)
    env["BACKUP_FILE"] = str(plain_backup)

    result = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/restore_postgres.sh")],
        env=env, capture_output=True, text=True, check=False,
    )

    assert result.returncode == 2
    assert "Refusing unencrypted backup" in result.stderr
    assert not Path(env["PG_RESTORE_LOG"]).exists()
