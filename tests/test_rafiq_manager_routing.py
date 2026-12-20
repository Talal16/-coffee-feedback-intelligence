"""The manager routes to real skills only, covers every Rafiq skill, and shares the identity kit's announcements."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANAGER = (ROOT / ".agents" / "skills" / "rafiq-manager" / "SKILL.md").read_text(encoding="utf-8")
IDENTITY = json.loads((ROOT / "docs" / "brand" / "rafiq-identity.json").read_text(encoding="utf-8"))


def test_every_routed_path_exists_and_every_skill_is_routed():
    routed = set(re.findall(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md", MANAGER))
    for skill in routed:
        assert (ROOT / ".agents" / "skills" / skill / "SKILL.md").exists(), skill
    on_disk = {p.parent.name for p in (ROOT / ".agents" / "skills").glob("*/SKILL.md")} - {"rafiq-manager"}
    assert on_disk <= routed, on_disk - routed


def test_capabilities_in_the_table_are_identity_products():
    labels = set(re.findall(r"^\| (Feedback Intelligence|Business Improvement|R&D|Finance) \|", MANAGER, re.M))
    products = {p["en"] for p in IDENTITY["products"].values()}
    assert labels and labels <= products


def test_manager_uses_the_kit_announcements_and_guards_false_claims():
    assert IDENTITY["announcements"]["feedback-intelligence"] in MANAGER
    assert "Never say papers were searched" in MANAGER
    assert "If no Rafiq skill matches" in MANAGER
    assert MANAGER.index("## Rafiq identity kit") < MANAGER.index("## Automatic routing protocol")
