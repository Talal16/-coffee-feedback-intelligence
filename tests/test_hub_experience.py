"""Hub experience: identity, honest platform chooser, quick start, privacy, and the optional disclosed counter."""
import html
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_hub_x", ROOT / "scripts" / "build_hub.py")
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)
PLATFORMS = json.loads((ROOT / "docs" / "product" / "RAFIQ_PLATFORMS.json").read_text(encoding="utf-8"))["platforms"]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("hubx")
    hub.OPTIONS["growth_endpoint"] = None
    hub.build(out)
    return out


def test_platform_chooser_is_honest(site):
    for lang, path in (("ar", site / "try" / "index.html"), ("en", site / "en" / "try" / "index.html")):
        page = path.read_text(encoding="utf-8")
        for x in PLATFORMS:
            assert f'id="platform-{x["id"]}"' in page and html.escape(x["note_" + lang]) in page
        buttons = re.findall(r'<a class="button primary" href="([^"]+)" data-track="install_clicked"', page)
        verified_links = {x["link"] for x in PLATFORMS if x.get("link") and x["status"] == "verified"}
        assert set(buttons) == verified_links  # no button for an untested route
        assert "--permission" in page and "--business" in page


def test_home_explains_how_it_works_privacy_and_difference(site):
    page = (site / "en" / "index.html").read_text(encoding="utf-8")
    for text in ("How it works", "Not a generic chatbot", "Your privacy", "No usage analytics are switched on",
                 "turn on Rafiq R&amp;D"):
        assert text in page, text
    assert "This site uses no cookies or tracking." in page and "rafiq-growth.js" not in page


def test_logo_goes_to_the_platform_home_with_an_accessible_label(site):
    page = (site / "en" / "skills" / "index.html").read_text(encoding="utf-8")
    assert '<a class="brand" href="../../en/index.html" aria-label="Rafiq — platform home">' in page


def test_optional_counter_is_disclosed_and_same_origin(tmp_path):
    hub.OPTIONS["growth_endpoint"] = "https://api.rafiq.example/api/v1"
    try:
        hub.build(tmp_path / "s")
    finally:
        hub.OPTIONS["growth_endpoint"] = None
    page = (tmp_path / "s" / "en" / "index.html").read_text(encoding="utf-8")
    assert '<script src="../rafiq-growth.js" data-endpoint="https://api.rafiq.example/api/v1"' in page
    assert "connect-src https://api.rafiq.example" in page and "totals only" in page
    assert (tmp_path / "s" / "rafiq-growth.js").exists()
