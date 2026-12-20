"""The core journey end to end on the integrated head, with one Rafiq identity throughout:

owner's Excel feedback -> local X-Ray (problem, evidence, action, measure, R&D offer)
-> Rafiq R&D (search, DOI verification, solution cards; network replaced by recorded answers)
-> Rafiq cards over the public MCP endpoint (feedback card + R&D card, text fallback)
-> tenant workspace: owner approves the action -> Growth Intelligence counts it (aggregate only)
-> plugin package carries the same skills and identity version.
"""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import openpyxl

from cfi.api.dependencies import TenantPrincipal
from cfi.core.config import get_settings
from cfi.db.models import GrowthDailyCount, Issue
from tests.test_rafiq_roles import _rpc, _token, env  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
IDENTITY = json.loads((ROOT / "docs" / "brand" / "rafiq-identity.json").read_text(encoding="utf-8"))
VERSION = IDENTITY["identity_version"]


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_core_journey(env, tmp_path, monkeypatch):
    client, db, state = env

    # 1. The owner's own feedback, as an Excel export, analysed by the plugin's copy of the skill.
    rows = list(__import__("csv").reader((ROOT / "examples" / "business-xray" / "nile-bean" / "feedback.csv")
                                         .read_text(encoding="utf-8").splitlines()))
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    book.save(tmp_path / "reviews.xlsx")
    skill = tmp_path / "plugin"
    shutil.copytree(ROOT / "plugins" / "rafiq-feedback-intelligence", skill)
    done = subprocess.run([sys.executable, "-I", str(skill / "skills" / "rafiq-business-xray" / "scripts" / "xray.py"),
                           "--business", "Nile Bean", "--permission", "--feedback", str(tmp_path / "reviews.xlsx"),
                           "--out", str(tmp_path / "report")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    report = json.loads((tmp_path / "report" / "report.json").read_text(encoding="utf-8"))
    card = report["cards"][0]
    assert card["problem"]["topic"] == "speed" and card["rd_offer"]["recommended"] is True
    assert report["identity_version"] == VERSION

    # 2. The owner chooses Rafiq R&D. Recorded scholarly answers stand in for the network here.
    rd = _module("rd_e2e", skill / "skills" / "rafiq-rd" / "scripts" / "research.py")
    works = {"results": [{"id": "W1", "doi": "https://doi.org/10.1016/j.jom.2018.05.001", "type": "article",
                          "title": "Worth the wait? How restaurant waiting time influences customer behavior and revenue",
                          "publication_year": 2018, "is_retracted": False, "authorships": [], "primary_location": {}}]}
    crossref = {"message": {"DOI": "10.1016/j.jom.2018.05.001", "issued": {"date-parts": [[2018]]},
                            "title": ["Worth the wait? How restaurant waiting time influences customer behavior and revenue"]}}
    monkeypatch.setattr(rd.time, "sleep", lambda s: None)
    monkeypatch.setattr(rd, "fetch_json", lambda url, timeout=20: works if "openalex" in url else crossref)
    log = rd.search("restaurant waiting time revenue", limit=1)
    sources = rd.verify(log["sources"])
    assert log["live_search"] and sources[0]["verified"] == "verified"
    example = (skill / "skills" / "rafiq-rd" / "references" / "research-process.md").read_text(encoding="utf-8")
    solution = json.loads(example.split("```json\n")[1].split("```")[0])[0]
    solution["evidence"] = ["R1"]
    assert rd.check_cards([solution], sources) == []

    # 3. Both results shown as Rafiq cards through the public, data-free MCP endpoint.
    monkeypatch.setenv("CFI_PUBLIC_MCP_ENABLED", "true")
    get_settings.cache_clear()
    try:
        def public(name, args):
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
            return client.post("/api/v1/mcp/public", json=body).json()["result"]
        fb = public("show_feedback_cards", {"cards": report["cards"]})
        rdc = public("show_rd_solutions", {"cards": [solution], "sources": sources})
    finally:
        get_settings.cache_clear()
    assert fb["structuredContent"]["identity"]["header"] == "✦ رفيق | Feedback Intelligence"
    assert rdc["structuredContent"]["items"][0]["sources"][0]["verified"] is True
    for result in (fb, rdc):
        assert result["_meta"]["rafiq/identity_version"] == VERSION
        assert result["content"][0]["text"].endswith("تقرير من رفيق · Powered by CFI")

    # 4. With the full workspace: the owner approves the action; Growth Intelligence (enabled for this test only)
    #    counts the approval and the MCP card call as aggregates, with no tenant id or text.
    monkeypatch.setenv("CFI_GROWTH_COLLECTION_ENABLED", "true")
    get_settings.cache_clear()
    try:
        issue = Issue(id=str(uuid4()), tenant_id="owner-a", title=card["problem"]["en"],
                      description=card["action"]["en"], evidence_ids=card["evidence"]["feedback_ids"],
                      metric_name="prep minutes", approval_status="proposed")
        db.add(issue)
        db.commit()
        token = _token(client, state)
        state["principal"] = TenantPrincipal("owner-a", role="owner")
        assert client.post(f"/api/v1/issues/{issue.id}/approval", json={"approve": True}).status_code == 200
        shown = _rpc(client, token, "tools/call", {"name": "show_feedback_results"}).json()["result"]
        assert shown["structuredContent"]["items"][0]["status"] == "approved"
        counts = {r.event_name: r.count for r in db.query(GrowthDailyCount).all()}
        assert counts.get("action_approved") == 1 and counts.get("skill_invoked", 0) >= 1
        stored = json.dumps([r.__dict__ for r in db.query(GrowthDailyCount).all()], default=str)
        assert "owner-a" not in stored and card["problem"]["en"] not in stored
    finally:
        get_settings.cache_clear()

    # 5. The package that installs into agents is the canonical one.
    sums = (ROOT / "plugins" / "rafiq-feedback-intelligence" / "checksums.sha256").read_text(encoding="utf-8")
    xray_digest = hashlib.sha256((ROOT / ".agents" / "skills" / "rafiq-business-xray" / "scripts" / "xray.py")
                                 .read_bytes()).hexdigest()
    assert f"{xray_digest}  skills/rafiq-business-xray/scripts/xray.py" in sums
