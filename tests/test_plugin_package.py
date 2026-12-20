"""The Rafiq plugin package is generated from canonical sources, current, valid, and free of secrets or data."""
import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_plugins", ROOT / "scripts" / "build_plugins.py")
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)


def test_committed_package_is_current_and_valid():
    assert bp.main(["--check"]) == 0


def test_validation_catches_secrets_data_and_unknown_links():
    files = bp.build()
    skill = bp.OUT / "skills" / "rafiq-rd" / "SKILL.md"
    files[skill] = files[skill] + b"\nkey: sk-" + b"a" * 30 + b"\nsee https://made-up-rafiq.example.net/x\n"
    files[bp.OUT / "skills" / "rafiq-rd" / "customers.csv"] = b"name,phone\n"
    problems = bp.validate(files)
    assert any("looks like a credential" in p for p in problems)
    assert any("customers.csv" in p for p in problems)
    assert any("unlisted host made-up-rafiq.example.net" in p for p in problems)
    assert any("checksum mismatch" in p for p in problems)


def test_every_packaged_skill_carries_the_current_identity_and_attribution():
    files = {p.relative_to(bp.OUT).as_posix(): d for p, d in bp.build().items() if p.is_relative_to(bp.OUT)}
    for skill in bp.SPEC["skills"]:
        kit = files[f"skills/{skill}/references/identity-kit.md"].decode()
        assert f"identity v{bp.IDENTITY['identity_version']}" in kit and "Powered by Coffee Feedback Intelligence" in kit
    for legal in ("LICENSE", "NOTICE", "CREATOR.md"):
        assert files[legal]


def test_only_standalone_skills_are_packaged():
    assert all(bp.REGISTRY[s]["standalone"] for s in bp.SPEC["skills"])
    assert "rafiq-manager" not in bp.SPEC["skills"]


CLAUDE = shutil.which("claude")


@pytest.mark.skipif(not CLAUDE, reason="Claude Code CLI not installed")
def test_claude_code_validator_accepts_the_plugin_and_marketplace():
    for target in (bp.OUT, ROOT):
        done = subprocess.run([CLAUDE, "plugin", "validate", str(target)], capture_output=True, text=True, timeout=120)
        assert done.returncode == 0 and "Validation passed" in done.stdout, done.stdout + done.stderr
