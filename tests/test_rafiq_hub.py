"""The public hub, Business X-Ray, skill registry and installer. No network and no database."""
import importlib.util
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
XRAY = ROOT / ".agents" / "skills" / "rafiq-business-xray" / "scripts" / "xray.py"
NILE = ROOT / "examples" / "business-xray" / "nile-bean"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


hub = _load("build_hub", ROOT / "scripts" / "build_hub.py")
installer = _load("rafiq_install", ROOT / "scripts" / "rafiq_install.py")
xray = hub.xray
REGISTRY = installer.load_registry()
STANDALONE = [s for s in REGISTRY.values() if s["standalone"]]
# Wording that breaks the manifesto: workforce cuts as a goal, or promised returns.
BANNED = re.compile(r"lay ?offs?|fire (?:staff|people)|cut (?:staff|jobs)|replace (?:your )?(?:staff|employees|team)|fewer employees"
                    r"|guaranteed (?:revenue|roi|return|growth)|تسريح|فصل الموظفين|استبدال الموظفين|إيراد مضمون|عائد مضمون", re.I)


def brief(**changes) -> dict:
    return {"schema": 1, "data_mode": "owner", "feedback_permission": True, "business": {"name": "Test Cafe"},
            "sources": [{"id": "s", "title": "Owner"}], **changes}


def rows(n: int, text: str = "slow service", rating: int = 2) -> list[dict]:
    return [{"id": str(i), "rating": rating, "text": text, "date": "", "branch": ""} for i in range(n)]


# --- Business X-Ray

def test_topic_matcher_is_the_platform_one():
    copy = XRAY.with_name("topics.py").read_text(encoding="utf-8")
    assert copy == (ROOT / "cfi" / "services" / "competitor_topics.py").read_text(encoding="utf-8")


def test_demo_finds_the_planted_problems_with_evidence():
    data = json.loads((NILE / "brief.json").read_text(encoding="utf-8"))
    feedback, skipped = xray.read_feedback(NILE / "feedback.csv")
    result = xray.analyse(data, feedback, skipped)
    assert result["quality"] == ["speed", "wifi"]
    ids = {r["id"] for r in feedback}
    for topic in result["topics"]:
        assert topic["positive"] == len(topic["praise_ids"]) and topic["negative"] == len(topic["complaint_ids"])
        assert set(topic["praise_ids"] + topic["complaint_ids"]) <= ids
    assert result["revenue"][0]["kind"] == "requested" and result["revenue"][0]["topic"] == "variety"


def test_below_the_minimum_nothing_is_concluded():
    result = xray.analyse(brief(), rows(9))
    assert result["coverage"]["level"] == "none"
    assert result["topics"] == result["quality"] == result["revenue"] == []
    assert result["average_rating"] is None
    page = xray.render(brief(), rows(9), result, "en")
    assert "There is not enough feedback" in page and "Aim for at least 30" in page
    assert xray.analyse(brief(), rows(10))["quality"] == ["speed"]


@pytest.mark.parametrize("change, message", [
    ({"business": {"name": "X", "facts": [{"label": "a", "value": "b"}]}}, "source is required"),
    ({"market": [{"statement": "Big", "sources": ["nope"]}]}, "unknown source"),
    ({"competitors": [{"name": "R", "sources": ["s"]}]}, "name and a reason"),
    ({"sources": [{"id": "s", "title": "t", "url": "javascript:alert(1)"}]}, "http"),
    ({"sources": [{"id": "s", "title": "t", "url": "https://maps.app.goo.gl/x"}],
      "competitors": [{"name": "R", "reason": "near", "sources": ["s"]}]}, "Google"),
    ({"sources": [{"id": "s", "title": "t", "url": "https://www.google.com/maps/x"}],
      "competitors": [{"name": "R", "reason": "near", "sources": ["s"]}]}, "Google"),
    ({"data_mode": "real"}, "data_mode"),
])
def test_unsupported_claims_are_refused(change, message):
    with pytest.raises(xray.BriefError, match=message):
        xray.check_brief(brief(**change))


def test_feedback_needs_permission_and_never_joins_a_public_example():
    with pytest.raises(xray.BriefError, match="permission"):
        xray.analyse(brief(feedback_permission="yes"), rows(1))
    with pytest.raises(xray.BriefError, match="public research"):
        xray.analyse(brief(data_mode="public"), rows(1))


def test_bad_and_repeated_rows_are_counted_not_repaired(tmp_path):
    f = tmp_path / "f.csv"
    f.write_text("ID,Rating,Text,occurred_at\n1,5,good,2026-01-01\n1,5,good,2026-01-01\n2,9,bad,\n3,nan,x,\n4,,,\n5,4.5,x,\n"
                 ",5,great,\n,5,great,\n6,4,\"two\nlines\",soon\n", encoding="utf-8-sig")
    got, skipped = xray.read_feedback(f)
    assert [r["rating"] for r in got] == [5, 5, 5, 4]  # two undated "great" rows may be two customers
    assert got[-1]["text"] == "two\nlines" and got[-1]["date"] == ""
    assert dict(skipped) == {"duplicate": 1, "invalid_rating": 3, "empty": 1, "unreadable_date": 1}


def test_report_escapes_input_and_removes_contact_details():
    data = brief(business={"name": "<script>alert(1)</script>"})
    feedback = rows(10, 'slow <img src=x onerror=1> call 0100 123 4567 or me@mail.com')
    page = xray.render(data, feedback, xray.analyse(data, feedback), "en")
    assert "<script" not in page and "<img" not in page
    assert "me@mail.com" not in page and "4567" not in page


def test_command_line_runs_alone_from_a_copied_folder(tmp_path):
    for name, data in installer.payload(REGISTRY["rafiq-business-xray"]).items():
        (tmp_path / "skill" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "skill" / name).write_bytes(data)
    cmd = [sys.executable, "-I", "scripts/xray.py", "--brief", str(NILE / "brief.json"), "--out", str(tmp_path / "out")]
    done = subprocess.run([*cmd, "--feedback", str(NILE / "feedback.csv")], cwd=tmp_path / "skill", capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "Powered by Coffee Feedback Intelligence" in (tmp_path / "out" / "report.html").read_text(encoding="utf-8")
    bad = subprocess.run([*cmd, "--feedback", str(tmp_path / "missing.csv")], cwd=tmp_path / "skill", capture_output=True, text=True)
    assert bad.returncode == 2 and "X-Ray stopped" in bad.stderr


# --- Registries

@pytest.mark.parametrize("skill", REGISTRY.values(), ids=list(REGISTRY))
def test_registry_matches_the_files(skill):
    folder = ROOT / skill["path"]
    assert installer.digest(installer.skill_files(folder)) == skill["sha256"], "run: python scripts/rafiq_install.py refresh-registry"
    head = (folder / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
    assert re.search(rf"^name: {re.escape(skill['id'])}$", head, re.M) and "description:" in head
    assert re.fullmatch(r"\d+\.\d+\.\d+", skill["version"]) and skill["permissions"] and skill["data_handling"]
    assert (ROOT / skill["documentation"]).is_file()
    assert bool(skill["platforms"]) == skill["standalone"]
    for target, entry in skill["platforms"].items():
        assert target in installer.TARGETS and entry["status"] in ("verified", "documented") and entry["reference"].startswith("https://")


def test_every_skill_is_registered():
    assert {p.parent.name for p in (ROOT / ".agents" / "skills").glob("*/SKILL.md")} == set(REGISTRY)


@pytest.mark.parametrize("skill", STANDALONE, ids=[s["id"] for s in STANDALONE])
def test_standalone_skills_do_not_point_outside_themselves(skill):
    folder = (ROOT / skill["path"]).resolve()
    for page in folder.rglob("*.md"):
        for link in re.findall(r"\]\(([^)#\s]+)", page.read_text(encoding="utf-8")):
            if not link.startswith(("http:", "https:", "mailto:")):
                target = (page.parent / link).resolve()
                assert target.is_relative_to(folder) and target.exists(), f"{page}: {link}"


def test_results_are_complete_and_keep_the_manifesto():
    results = hub.load("RAFIQ_RESULTS.json")["results"]
    assert len({r["id"] for r in results}) == len(results) == 11
    for r in results:
        for key in ("name", "problem", "inputs", "deliverables", "delivery", "evidence", "acceptance", "limitations", "pricing_model"):
            assert r[key]["ar"] and r[key]["en"]
        assert r["status"] == "by_request"


def test_recommendations_keep_the_manifesto():
    text = json.dumps([xray.ADVICE, xray.TEXT, hub.load("RAFIQ_RESULTS.json"), hub.load("RAFIQ_SKILLS.json")], ensure_ascii=False)
    assert not BANNED.search(text), BANNED.search(text)
    assert BANNED.search("a plan to lay off people and cut staff")


# --- Installer

SKILL = REGISTRY["rafiq-business-xray"]


def test_install_is_repeatable_and_reversible(tmp_path):
    dest = installer.destination(SKILL["id"], "claude-code", "user", None, tmp_path)
    assert dest == tmp_path / ".claude" / "skills" / "rafiq-business-xray"
    assert installer.install(SKILL, dest) == "installed"
    assert installer.install(SKILL, dest) == "unchanged"
    assert (dest / "docs" / "CREATOR.md").is_file() and (dest / "LICENSE").is_file() and (dest / "NOTICE").is_file()
    assert [p.name for p in (tmp_path / ".claude").iterdir()] == ["skills"]  # no staging folder left behind
    assert installer.uninstall(dest) == [] and not dest.exists()


def test_install_never_overwrites_other_peoples_files(tmp_path):
    dest = tmp_path / "skills" / "rafiq-business-xray"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("mine")
    for action in (lambda: installer.install(SKILL, dest), lambda: installer.uninstall(dest)):
        with pytest.raises(installer.InstallError, match="not installed by Rafiq"):
            action()
    assert (dest / "SKILL.md").read_text() == "mine"


def test_edited_files_stop_an_update_and_survive_uninstall(tmp_path):
    dest = tmp_path / "skills" / "x"
    installer.install(SKILL, dest)
    (dest / "SKILL.md").write_text("edited")
    (dest / "notes.txt").write_text("mine")
    with pytest.raises(installer.InstallError, match="SKILL.md, notes.txt"):
        installer.install(SKILL, dest)
    assert installer.uninstall(dest) == ["SKILL.md", "notes.txt"]
    assert sorted(p.name for p in dest.iterdir()) == ["SKILL.md", "notes.txt"]


def _older(dest: Path) -> None:
    """Make an install look like an earlier version with different, unedited content."""
    (dest / "SKILL.md").write_bytes(b"old")
    marker = json.loads((dest / installer.MARKER).read_text(encoding="utf-8"))
    marker["files"]["SKILL.md"] = installer.sha(b"old")
    (dest / installer.MARKER).write_text(json.dumps(marker), encoding="utf-8")


def test_update_replaces_an_older_version_and_rolls_back_on_failure(tmp_path, monkeypatch):
    dest = tmp_path / "skills" / "x"
    installer.install(SKILL, dest)
    _older(dest)
    real, calls = os.replace, []

    def fail_second(a, b):
        calls.append(b)
        if len(calls) == 2:
            raise OSError("disk full")
        real(a, b)

    with monkeypatch.context() as m:
        m.setattr(installer.os, "replace", fail_second)
        with pytest.raises(OSError, match="disk full"):
            installer.install(SKILL, dest)
    assert (dest / "SKILL.md").read_bytes() == b"old"
    assert installer.install(SKILL, dest) == "updated"
    assert (dest / "SKILL.md").read_bytes() != b"old"


def test_a_marker_cannot_reach_outside_the_skill(tmp_path):
    dest = tmp_path / "skills" / "x"
    installer.install(SKILL, dest)
    victim = tmp_path / "skills" / "victim.txt"
    victim.write_text("keep")
    for name in ("../victim.txt", str(victim), "..\\victim.txt"):
        (dest / installer.MARKER).write_text(json.dumps({"installer": "rafiq", "files": {name: installer.sha(b"keep")}}))
        with pytest.raises(installer.InstallError):
            installer.uninstall(dest)
    assert victim.read_text() == "keep"


def test_a_changed_source_file_stops_the_install(tmp_path):
    with pytest.raises(installer.InstallError, match="do not match"):
        installer.install({**SKILL, "sha256": "0" * 64}, tmp_path / "x" / "y")
    assert not (tmp_path / "x").exists()


def test_install_command_needs_consent(tmp_path):
    cmd = [sys.executable, str(ROOT / "scripts" / "rafiq_install.py"), "install", SKILL["id"], "--target", "claude-code",
           "--scope", "project", "--project", str(tmp_path)]

    def run(*extra):
        return subprocess.run([*cmd, *extra], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")

    refused = run()
    assert refused.returncode == 2 and "approval" in refused.stderr and "Writes" in refused.stdout
    assert run("--dry-run").returncode == 0 and not list(tmp_path.iterdir())
    assert run("--yes").returncode == 0
    assert (tmp_path / ".claude" / "skills" / SKILL["id"] / "SKILL.md").is_file()


def test_repository_skills_are_not_installed_alone():
    with pytest.raises(installer.InstallError, match="Clone the repository"):
        installer.check_skill(REGISTRY["rafiq-manager"], "claude-code")


# --- Hub

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.links += [a[k] for k in ("href", "src") if a.get(k)]
        if a.get("id"):
            self.ids.append(a["id"])


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("hub")
    hub.build(out)
    parsed = {}
    for page in out.rglob("*.html"):
        parser = Links()
        parser.feed(page.read_text(encoding="utf-8"))
        parsed[page.resolve()] = parser
    return out, parsed


def test_every_internal_link_works(site):
    out, parsed = site
    assert len(parsed) == 2 * len(hub.PAGES) + 4
    for page, parser in parsed.items():
        assert len(parser.ids) == len(set(parser.ids)), page
        for link in parser.links:
            if link.startswith("https://"):
                continue
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            assert target.is_relative_to(out.resolve()) and target.is_file(), f"{page}: {link}"
            assert not anchor or anchor in parsed[target].ids, f"{page}: {link}"


def test_every_page_has_attribution_direction_and_no_banned_wording(site):
    for page in site[1]:
        text = page.read_text(encoding="utf-8")
        assert "Powered by Coffee Feedback Intelligence" in text and hub.REPO in text
        assert 'lang="ar" dir="rtl"' in text or 'lang="en" dir="ltr"' in text
        assert not BANNED.search(text), page


def test_site_has_no_founder_area_or_third_party_code(site):
    out, parsed = site
    for page in parsed:
        text = page.read_text(encoding="utf-8")
        assert "founder" not in text.lower() and "rafiq-founder-private" not in text
        assert not re.search(r"<(?:script|link|img|iframe)[^>]+https?://", text)
        assert "Content-Security-Policy" in text
    js = (out / "hub.js").read_text(encoding="utf-8")
    assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|localStorage|cookie", js)


def test_cilantro_is_a_labelled_example_without_customer_feedback(site):
    page = (site[0] / "reports" / "cilantro-en.html").read_text(encoding="utf-8")
    assert "not a Rafiq customer" in page and "There is not enough feedback" in page
    assert not (hub.DEMO / "cilantro" / "feedback.csv").exists()


def test_build_refuses_a_folder_with_other_files(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(SystemExit, match="other files"):
        hub.build(tmp_path)
    assert (tmp_path / "keep.txt").exists()
