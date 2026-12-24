"""Rafiq R&D research tools: real search when available, honest when not, verified citations only, valid pilots."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".agents" / "skills" / "rafiq-rd" / "scripts" / "research.py"
spec = importlib.util.spec_from_file_location("rafiq_research", SCRIPT)
research = importlib.util.module_from_spec(spec)
spec.loader.exec_module(research)

OPENALEX = {"results": [
    {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1000/ABC.1", "title": "A randomized field experiment "
     "on restaurant queues", "publication_year": 2021, "type": "article", "cited_by_count": 12, "is_retracted": False,
     "authorships": [{"author": {"display_name": "A. Author"}}], "primary_location": {"source": {"display_name": "J"}}},
    {"id": "https://openalex.org/W2", "doi": None, "title": "Waiting lines: a systematic review", "publication_year": 2009,
     "type": "review", "cited_by_count": 3, "is_retracted": False, "authorships": [], "primary_location": {}},
    {"id": "https://openalex.org/W3", "doi": "10.2139/ssrn.1", "title": "Virtual queues", "publication_year": 2022,
     "type": "preprint", "is_retracted": False, "authorships": [], "primary_location": {"source": {"display_name": "SSRN"}}},
    {"id": "https://openalex.org/W4", "doi": "10.1000/retracted", "title": "Fake speed gains", "publication_year": 2020,
     "type": "article", "is_retracted": True, "authorships": [], "primary_location": {}},
]}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(research.time, "sleep", lambda s: None)


def fake_network(monkeypatch, routes):
    calls = []

    def fetch(url, timeout=20):
        calls.append(url)
        for prefix, answer in routes:
            if url.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise URLError("unexpected url " + url)
    monkeypatch.setattr(research, "fetch_json", fetch)
    return calls


def test_search_records_what_ran_and_grades_flags_sources(monkeypatch):
    calls = fake_network(monkeypatch, [("https://api.openalex.org/works?", OPENALEX)])
    log = research.search("restaurant waiting time", limit=4, since=2005)
    assert log["live_search"] is True and log["api"] == "openalex" and len(calls) == 1
    assert "from_publication_date%3A2005-01-01" in calls[0] and "Cafe" not in calls[0]
    s = {x["id"]: x for x in log["sources"]}
    assert s["R1"]["evidence_level"] == "experiment" and s["R1"]["doi"] == "10.1000/abc.1"
    assert s["R2"]["evidence_level"] == "systematic_review" and "no DOI: verify the link by hand" in s["R2"]["flags"]
    assert any("older than" in f for f in s["R2"]["flags"])
    assert s["R3"]["evidence_level"] == "preprint" and "not peer reviewed" in s["R3"]["flags"]
    assert "retracted: do not use" in s["R4"]["flags"]
    assert all(x["verified"] == "not_checked" for x in log["sources"])


def test_falls_back_to_crossref_then_says_no_search_ran(monkeypatch):
    crossref = {"message": {"items": [{"DOI": "10.1000/x", "title": ["Queue study"], "issued": {"date-parts": [[2020]]},
                                       "type": "journal-article"}]}}
    fake_network(monkeypatch, [("https://api.openalex.org", HTTPError("u", 409, "key", {}, None)),
                               ("https://api.crossref.org/works?", crossref)])
    log = research.search("queue study")
    assert log["api"] == "crossref" and log["attempts"][0] == {"api": "openalex", "status": "failed", "error": "HTTPError 409"}
    fake_network(monkeypatch, [])
    offline = research.search("queue study")
    assert offline["live_search"] is False and offline["sources"] == []
    assert "No live literature search was performed" in offline["note"]


def test_query_must_be_research_words_of_reasonable_length():
    with pytest.raises(research.ResearchError):
        research.search("ab")


def test_verify_marks_matches_mismatches_and_missing(monkeypatch):
    sources = [{"id": "R1", "doi": "10.1000/ok", "title": "Queue study in cafes"},
               {"id": "R2", "doi": "10.1000/other", "title": "Queue study in cafes"},
               {"id": "R3", "doi": "10.1000/missing", "title": "Gone"},
               {"id": "R4", "doi": None, "title": "No doi"}]
    fake_network(monkeypatch, [
        ("https://api.crossref.org/works/10.1000/ok", {"message": {"DOI": "10.1000/ok", "title": ["Queue study in cafes"],
                                                                "issued": {"date-parts": [[2019]]}}}),
        ("https://api.crossref.org/works/10.1000/other", {"message": {"DOI": "10.1000/other", "title": ["Soil chemistry"]}}),
        ("https://api.crossref.org/works/10.1000/missing", HTTPError("u", 404, "nf", {}, None)),
        ("https://api.openalex.org/works/doi:10.1000/missing", HTTPError("u", 404, "nf", {}, None)),
    ])
    out = {s["id"]: s for s in research.verify(sources)}
    assert out["R1"]["verified"] == "verified" and out["R1"]["year"] == 2019
    assert out["R2"]["verified"] == "title_mismatch" and out["R2"]["registry_title"] == "Soil chemistry"
    assert out["R3"]["verified"] == "not_found_or_unreachable"
    assert out["R4"]["verified"] == "no_doi"


def card(**changes):
    base = json.loads((ROOT / ".agents" / "skills" / "rafiq-rd" / "references" / "research-process.md")
                      .read_text(encoding="utf-8").split("```json\n")[1].split("```")[0])[0]
    base.update(changes)
    return base


VERIFIED = [{"id": "R4", "doi": "10.1000/ok", "title": "Worth the wait", "year": 2018, "verified": "verified",
             "retracted": False, "evidence_level": "observational", "flags": []},
            {"id": "R9", "doi": "10.1000/bad", "title": "Bad", "verified": "verified", "retracted": True,
             "evidence_level": "experiment", "flags": ["retracted: do not use"]},
            {"id": "R7", "doi": "10.1000/u", "title": "U", "verified": "title_mismatch", "evidence_level": "unclassified",
             "flags": []}]


def test_documented_example_card_is_valid():
    assert research.check_cards([card()], VERIFIED) == []


@pytest.mark.parametrize("changes,expected", [
    ({"evidence": ["R9"]}, "not a verified, unretracted source"),
    ({"evidence": ["R7"]}, "not a verified, unretracted source"),
    ({"evidence": ["R99"]}, "not a verified, unretracted source"),
    ({"measurement": ""}, "'measurement' is missing"),
    ({"cost": {"amount": 5000}}, "needs a basis"),
    ({"proposed_action": "Reduce headcount by two and measure layoffs saved"}, "staff cuts"),
])
def test_cards_with_unsupported_content_are_refused(changes, expected):
    assert any(expected in p for p in research.check_cards([card(**changes)], VERIFIED))


def test_baseline_needs_a_source_and_before_after_cannot_prove():
    exp = dict(card()["experiment"], baseline={"value": 14, "source": ""}, comparison="before_after",
               decision_rule="If time drops, this proves the line works")
    problems = research.check_cards([card(experiment=exp)], VERIFIED)
    assert any("baseline value needs its source" in p for p in problems)
    assert any("cannot prove the cause" in p for p in problems)


def test_cards_command_renders_branded_page_offline(tmp_path):
    (tmp_path / "cards.json").write_text(json.dumps([card()]), encoding="utf-8")
    (tmp_path / "sources.json").write_text(json.dumps(VERIFIED), encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), "cards", "--cards", str(tmp_path / "cards.json"),
                           "--sources", str(tmp_path / "sources.json"), "--out", str(tmp_path / "out")],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    page = (tmp_path / "out" / "solution-cards.html").read_text(encoding="utf-8")
    assert "◆ رفيق | R&amp;D" in page and "◆ بواسطة رفيق — R&amp;D" in page
    assert "https://doi.org/10.1000/ok" in page and "Powered by Coffee Feedback Intelligence" in page
    assert json.loads((tmp_path / "out" / "solution-cards.json").read_text())["identity_version"]


@pytest.mark.skipif(not __import__("os").environ.get("RAFIQ_LIVE_RESEARCH"), reason="live network test, opt-in")
def test_live_search_and_verify():
    log = research.search("restaurant waiting time customer satisfaction", limit=3, since=2012)
    assert log["live_search"] and log["sources"]
    verified = research.verify(log["sources"])
    assert any(s["verified"] == "verified" for s in verified)


@pytest.mark.parametrize("title,level", [
    ("A natural experiment on restaurant waiting", "observational"),
    ("Quasi-experimental evidence from cafes", "observational"),
    ("Experimental design notes for queues", "unclassified"),
    ("A randomised controlled trial of queue signage", "experiment"),
])
def test_grading_does_not_overstate_experiments(title, level):
    assert research.grade(title, "article", None) == level


def test_oversized_response_is_refused(monkeypatch):
    class Big:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self, n):
            return b"x" * n
    monkeypatch.setattr(research, "urlopen", lambda *a, **k: Big())
    with pytest.raises(ValueError):
        research.fetch_json("https://api.openalex.org/works")
