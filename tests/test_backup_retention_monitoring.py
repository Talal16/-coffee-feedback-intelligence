"""Synthetic tests for backup freshness monitoring and retention pruning.

Runs only in the Linux CI shell environment, like tests/test_backup_scripts.py.
All artifacts are synthetic bytes; no database or real backup is used.
"""
import hashlib
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None,
    reason="Backup scripts are exercised in the Linux CI shell environment",
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FRESHNESS = REPO_ROOT / "scripts" / "check_backup_freshness.sh"
PRUNE = REPO_ROOT / "scripts" / "prune_backups.sh"


def _make_backup(directory: Path, when: datetime, *, corrupt: bool = False) -> Path:
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    name = f"cfi-{stamp}.dump.age"
    artifact = directory / name
    artifact.write_bytes(b"synthetic-encrypted-artifact")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if corrupt:
        digest = "0" * 64
    (directory / f"{name}.sha256").write_text(f"{digest}  {name}\n", encoding="utf-8")
    (directory / f"{name}.manifest.json").write_text("{}", encoding="utf-8")
    return artifact


def _run(script: Path, env: dict) -> subprocess.CompletedProcess:
    merged = {**os.environ, **env}
    return subprocess.run(
        ["bash", str(script)], env=merged, capture_output=True, text=True, check=False
    )


def test_fresh_verified_backup_passes(tmp_path):
    _make_backup(tmp_path, datetime.now(timezone.utc) - timedelta(hours=1))
    result = _run(FRESHNESS, {"BACKUP_DIR": str(tmp_path)})
    assert result.returncode == 0, result.stderr
    assert "BACKUP_OK" in result.stdout


def test_stale_backup_fails_alert_exit_code(tmp_path):
    _make_backup(tmp_path, datetime.now(timezone.utc) - timedelta(hours=60))
    result = _run(FRESHNESS, {"BACKUP_DIR": str(tmp_path), "MAX_AGE_HOURS": "26"})
    assert result.returncode == 1
    assert "BACKUP_STALE" in result.stderr


def test_missing_backups_fail_alert_exit_code(tmp_path):
    result = _run(FRESHNESS, {"BACKUP_DIR": str(tmp_path)})
    assert result.returncode == 1
    assert "BACKUP_STALE" in result.stderr


def test_checksum_mismatch_fails_as_corrupt(tmp_path):
    _make_backup(tmp_path, datetime.now(timezone.utc) - timedelta(hours=1), corrupt=True)
    result = _run(FRESHNESS, {"BACKUP_DIR": str(tmp_path)})
    assert result.returncode == 1
    assert "BACKUP_CORRUPT" in result.stderr


def test_prune_is_dry_run_by_default(tmp_path):
    old = datetime.now(timezone.utc) - timedelta(days=90)
    artifact = _make_backup(tmp_path, old)
    result = _run(PRUNE, {"BACKUP_DIR": str(tmp_path), "RETENTION_DAYS": "30", "KEEP_MIN": "1"})
    assert result.returncode == 0, result.stderr
    assert "DRY RUN" in result.stdout
    assert artifact.exists()


def test_prune_deletes_only_expired_backups_and_keeps_newest(tmp_path):
    now = datetime.now(timezone.utc)
    oldest = _make_backup(tmp_path, now - timedelta(days=90))
    middle = _make_backup(tmp_path, now - timedelta(days=60))
    newest_expired = _make_backup(tmp_path, now - timedelta(days=45))
    recent = _make_backup(tmp_path, now - timedelta(days=1))

    result = _run(PRUNE, {
        "BACKUP_DIR": str(tmp_path),
        "RETENTION_DAYS": "30",
        "KEEP_MIN": "2",
        "CFI_CONFIRM_PRUNE": "YES",
    })
    assert result.returncode == 0, result.stderr
    # With 4 backups and KEEP_MIN=2, only the two oldest are candidates; both are expired.
    # The two newest are always kept, even though newest_expired is past retention.
    assert not oldest.exists()
    assert not (tmp_path / f"{oldest.name}.sha256").exists()
    assert not middle.exists()
    assert newest_expired.exists()
    assert recent.exists()
