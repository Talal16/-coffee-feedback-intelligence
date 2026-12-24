"""Rafiq identity kit: one canonical definition, generated copies, and branded Rafiq Finance pages."""

import json
from pathlib import Path

from scripts import build_rafiq_identity as build

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "examples" / "rafiq-finance-journey" / "app"
SKILL = ROOT / ".agents" / "skills" / "financial-advisor" / "SKILL.md"


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_generated_identity_files_are_current():
    assert build.main(["--check"]) == 0


def test_canonical_identity_has_required_fields():
    identity = json.loads(build.CANONICAL.read_text(encoding="utf-8"))
    for key in ("identity_version", "family", "promise", "products", "header_template",
                "signature_template", "attribution", "platform_url", "palette",
                "response_contract", "rules"):
        assert key in identity
    assert identity["attribution"]["text"] == "Powered by Coffee Feedback Intelligence"
    # No production domain is invented: the canonical URL stays unset until the founder confirms it.
    assert identity["platform_url"]["canonical"] is None


def test_palette_text_contrast_meets_wcag_aa():
    palette = json.loads(build.CANONICAL.read_text(encoding="utf-8"))["palette"]
    assert _contrast(palette["ink"], palette["surface"]) >= 4.5
    assert _contrast(palette["brand"], palette["surface"]) >= 4.5
    assert _contrast("#FFFFFF", palette["brand"]) >= 4.5


def test_finance_skill_inherits_identity_kit():
    text = SKILL.read_text(encoding="utf-8")
    assert "references/identity-kit.md" in text
    assert "docs/brand/rafiq-identity.json" in text
    version = json.loads(build.CANONICAL.read_text(encoding="utf-8"))["identity_version"]
    reference = build.SKILL_REF.read_text(encoding="utf-8")
    assert f"identity v{version}" in reference


def test_every_finance_page_uses_shared_brand_components():
    for page in ("page.tsx", "feedback/page.tsx", "results/page.tsx"):
        source = (SITE / page).read_text(encoding="utf-8")
        assert "RafiqHeader" in source, page
        assert "RafiqFooter" in source, page
        assert 'className="brand"' not in source, f"{page} hard-codes its own logo"
    home = (SITE / "page.tsx").read_text(encoding="utf-8")
    assert "<RafiqWelcome/>" in home


def test_brand_components_keep_attribution_and_accessible_logo_link():
    source = (SITE / "rafiq-brand.tsx").read_text(encoding="utf-8")
    assert "aria-label=" in source
    assert "ID.attribution.url" in source and "ID.attribution.text" in source
    assert "NEXT_PUBLIC_RAFIQ_PLATFORM_URL" in source


def test_every_rafiq_skill_inherits_the_same_identity_version():
    identity = json.loads(build.CANONICAL.read_text(encoding="utf-8"))
    version = identity["identity_version"]
    assert set(identity["skills"]) == {p.parent.name for p in build.SKILLS_DIR.glob("*/SKILL.md")}
    for skill_id in identity["skills"]:
        kit = (build.SKILLS_DIR / skill_id / "references" / "identity-kit.md").read_text(encoding="utf-8")
        assert f"identity v{version}" in kit, skill_id
        assert identity["attribution"]["text"] in kit, skill_id
    assert build.unlinked_skills(identity) == []


def test_check_detects_an_unlinked_skill(tmp_path, monkeypatch):
    skills = tmp_path / "skills"
    (skills / "new-skill").mkdir(parents=True)
    (skills / "new-skill" / "SKILL.md").write_text("# New skill without the kit\n", encoding="utf-8")
    monkeypatch.setattr(build, "SKILLS_DIR", skills)
    identity = {"skills": {"new-skill": {"product": "rd", "role": "x"}}}
    assert build.unlinked_skills(identity) == ["new-skill"]
    assert build.unregistered_skills({"skills": {}}) == ["new-skill"]


def test_python_identity_matches_canonical_and_reports_are_branded():
    from cfi.services import rafiq

    identity = json.loads(build.CANONICAL.read_text(encoding="utf-8"))
    assert rafiq.IDENTITY_VERSION == identity["identity_version"]
    assert rafiq.header() == "◆ رفيق | Feedback Intelligence"
    assert f"identity kit v{identity['identity_version']}" in rafiq.PERSONA
    signed = rafiq.sign("body", language="en")
    assert signed.endswith(rafiq.ATTRIBUTION) and "◆ by Rafiq — Feedback Intelligence" in signed
    assert rafiq.sign(signed) == signed  # signed once only


def test_identity_kit_comes_first_so_direct_invocation_is_branded():
    for skill in build.SKILLS_DIR.glob("*/SKILL.md"):
        text = skill.read_text(encoding="utf-8")
        sections = [m.start() for m in __import__("re").finditer(r"^## ", text, __import__("re").M)]
        assert sections and text[sections[0]:].startswith("## Rafiq identity kit"), skill.parent.name
        assert "also when this skill is invoked directly" in text, skill.parent.name


def test_brand_assets_match_the_script_and_old_marks_are_gone():
    from scripts import build_brand_assets as assets

    assert assets.main(["--check"]) == 0
    for folder in (ROOT / "docs" / "brand", ROOT / "apps" / "dashboard" / "public" / "brand",
                   ROOT / "apps" / "customer-portal" / "public" / "brand"):
        assert not list(folder.glob("2?-ra-*.svg")) and not list(folder.glob("e-*.svg"))


def test_both_letters_of_the_mark_are_the_same_stroke():
    """The story says you and Rafiq are equal: rotating r by 180 degrees must give ra."""
    import re

    from scripts import build_brand_assets as assets

    def points(path):  # end points only; H and V carry one coordinate
        x = y = 0.0
        out = []
        for cmd, args in re.findall(r"([MVHA])([^MVHA]*)", path):
            n = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", args)]
            x, y = {"M": lambda: (n[0], n[1]), "V": lambda: (x, n[0]), "H": lambda: (n[0], y),
                    "A": lambda: (n[5], n[6])}[cmd]()
            out.append((x, y))
        return out

    turned = [(400 - x, 400 - y) for x, y in points(assets.R_YOU)]
    assert turned == points(assets.RA_RAFIQ)
