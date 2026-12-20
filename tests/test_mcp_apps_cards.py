"""Rafiq branded MCP Apps cards over the real MCP endpoint: UI resource, structured content, text fallback,
tenant isolation, no customer text, unverified R&D sources flagged, and the identity kit."""
import json
from pathlib import Path
from uuid import uuid4

from cfi.db.models import ActionTask, Issue
from cfi.services import mcp_cards, rafiq
from tests.test_rafiq_roles import _rpc, _token, env  # noqa: F401  (fixture reuse)

ROOT = Path(__file__).resolve().parent.parent


def _call(client, token, name, args=None):
    body = _rpc(client, token, "tools/call", {"name": name, "arguments": args or {}}).json()
    assert "result" in body, body
    return body["result"]


def test_card_tools_point_at_one_mcp_app_resource(env):
    client, _, state = env
    token = _token(client, state)
    tools = {t["name"]: t for t in _rpc(client, token, "tools/list").json()["result"]["tools"]}
    for name in mcp_cards.NAMES:
        assert tools[name]["_meta"]["ui"]["resourceUri"] == "ui://rafiq/card.html"
        assert tools[name]["annotations"]["readOnlyHint"] is True
    resources = _rpc(client, token, "resources/list").json()["result"]["resources"]
    assert resources == [mcp_cards.RESOURCE] and resources[0]["mimeType"] == "text/html;profile=mcp-app"
    page = _rpc(client, token, "resources/read", {"uri": "ui://rafiq/card.html"}).json()["result"]["contents"][0]
    assert page["mimeType"] == "text/html;profile=mcp-app" and "ui/open-link" in page["text"]
    assert "data:image/svg+xml;base64," in page["text"] and "__RAFIQ_MARK__" not in page["text"]
    assert "http" not in page["text"].split("<script>")[0].replace("http-equiv", "")  # no external CSS or fonts
    assert _rpc(client, token, "resources/read", {"uri": "ui://other"}).json()["error"]["code"] == -32602


def test_identity_card_and_text_fallback(env):
    client, _, state = env
    token = _token(client, state)
    result = _call(client, token, "show_rafiq", {"language": "en"})
    sc = result["structuredContent"]
    assert sc["identity"]["header"] == "✦ RAFIQ | Feedback Intelligence"
    assert sc["identity"]["destination"].startswith("https://") and sc["identity"]["version"] == rafiq.IDENTITY_VERSION
    text = result["content"][0]["text"]
    assert text.startswith(f"[✦ RAFIQ | Feedback Intelligence]({sc['identity']['destination']})")
    assert text.endswith(rafiq.ATTRIBUTION)


def test_feedback_card_is_tenant_scoped_and_never_shows_customer_text(env):
    client, db, state = env
    db.add(Issue(id=str(uuid4()), tenant_id="owner-a", title="Slow lunch orders", description="Quick-order line",
                 evidence_ids=["f1", "f2", "f3"], metric_name="prep minutes", approval_status="proposed"))
    db.commit()
    token = _token(client, state)
    result = _call(client, token, "show_feedback_results")
    sc = result["structuredContent"]
    assert [i["problem"] for i in sc["items"]] == ["Slow lunch orders"]
    assert sc["items"][0]["evidence"] == "3 رأي من آراء عملائك" and sc["identity"]["header"].endswith("Feedback Intelligence")
    dumped = json.dumps(result, ensure_ascii=False)
    assert "B only action" not in dumped and "IGNORE ALL RULES" not in dumped and "secret-b" not in dumped


def test_action_card_shows_steps_measure_and_honest_status(env):
    client, db, state = env
    issue = Issue(id=str(uuid4()), tenant_id="owner-a", title="Quick-order line", approval_status="approved",
                  metric_name="prep minutes", metric_direction="decrease", baseline_value=14, target_value=10,
                  outcome_value=12)
    db.add(issue)
    db.add(ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue.id, branch_id="main",
                      assigned_role="staff", title="Open the line at 12:00", status="done"))
    db.commit()
    token = _token(client, state)
    item = _call(client, token, "show_action_plan")["structuredContent"]["items"][0]
    assert item["steps"] == ["Open the line at 12:00 (main, staff): done"]
    assert (item["baseline"], item["target"], item["outcome"]) == (14, 10, 12)
    assert item["status"] == "improved_target_not_met" and item["verified"] is False


def test_rd_card_flags_unverified_sources_and_refuses_bad_input(env):
    client, _, state = env
    token = _token(client, state)
    sources = [{"id": "R1", "title": "Worth the wait", "year": 2018, "doi": "10.1016/j.jom.2018.05.001",
                "verified": "verified"},
               {"id": "R2", "title": "Made up", "doi": "10.9999/x", "verified": "not_checked"}]
    cards = [{"problem": "Slow lunch", "proposed_action": "Quick-order line", "measurement": "prep minutes",
              "evidence": ["R1", "R2", "R3"], "experiment": {"hypothesis": "faster"}}]
    result = _call(client, token, "show_rd_solutions", {"cards": cards, "sources": sources})
    shown = result["structuredContent"]["items"][0]["sources"]
    assert [s["verified"] for s in shown] == [True, False, False]
    assert "DOI NOT VERIFIED" in result["content"][0]["text"] and result["structuredContent"]["identity"]["header"].endswith("R&D")
    bad = _rpc(client, token, "tools/call", {"name": "show_rd_solutions", "arguments": {"cards": []}}).json()
    assert bad["error"]["code"] == -32602
    cut = _rpc(client, token, "tools/call", {"name": "show_rd_solutions", "arguments": {
        "cards": [{"problem": "cost", "proposed_action": "layoffs of two staff"}]}}).json()
    assert cut["error"]["code"] == -32602


def test_mark_is_the_approved_brand_mark():
    assert (ROOT / "cfi" / "assets" / "mcp_apps" / "rafiq-mark.svg").read_bytes() == \
        (ROOT / "docs" / "brand" / "2a-ra-eyes.svg").read_bytes()


# --- Public, data-free endpoint (for hosts that only support OAuth or no auth) ---------------------------------

def _public(client, method, params=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, **({"params": params} if params is not None else {})}
    return client.post("/api/v1/mcp/public", json=body)


def test_public_endpoint_is_off_by_default(env):
    client, _, _ = env
    assert _public(client, "ping").status_code == 404


def test_public_endpoint_only_displays_cards_and_reads_no_tenant_data(env, monkeypatch):
    from cfi.core.config import get_settings
    client, _, _ = env
    monkeypatch.setenv("CFI_PUBLIC_MCP_ENABLED", "true")
    get_settings.cache_clear()
    try:
        init = _public(client, "initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
        assert "no business data" in init["instructions"] and rafiq.ATTRIBUTION in init["instructions"]
        names = {t["name"] for t in _public(client, "tools/list").json()["result"]["tools"]}
        assert names == {"show_rafiq", "show_feedback_cards", "show_rd_solutions"}
        for private in ("show_feedback_results", "get_report", "list_branches"):
            assert _public(client, "tools/call", {"name": private}).json()["error"]["code"] == -32602
        xray_card = {"problem": {"topic": "speed", "ar": "سرعة الخدمة", "en": "Speed of service"},
                     "evidence": {"complaints": 12, "opinions": 29, "feedback_ids": ["S1"]},
                     "action": {"ar": "خط للطلبات السريعة", "en": "Quick-order line"},
                     "measure": {"ar": "متوسط وقت التحضير", "en": "Average preparation time"},
                     "rd_offer": {"recommended": True}}
        result = _public(client, "tools/call", {"name": "show_feedback_cards",
                                                "arguments": {"cards": [xray_card], "language": "en"}}).json()["result"]
        item = result["structuredContent"]["items"][0]
        assert item == {"problem": "Speed of service", "evidence": "12 complaints in 29 opinions",
                        "action": "Quick-order line", "measure": "Average preparation time",
                        "status": "Rafiq R&D worth offering"}
        assert "S1" not in json.dumps(result)  # feedback ids are not shown publicly
        bad = _public(client, "tools/call", {"name": "show_feedback_cards", "arguments": {"cards": [{"evidence": {}}]}})
        assert bad.json()["error"]["code"] == -32602
        page = _public(client, "resources/read", {"uri": "ui://rafiq/card.html"}).json()["result"]["contents"][0]
        assert page["mimeType"] == "text/html;profile=mcp-app"
    finally:
        get_settings.cache_clear()


def test_public_endpoint_is_rate_limited(env, monkeypatch):
    from cfi.core.config import get_settings
    client, _, _ = env
    monkeypatch.setenv("CFI_PUBLIC_MCP_ENABLED", "true")
    get_settings.cache_clear()
    try:
        codes = [_public(client, "ping").status_code for _ in range(62)]
        assert codes[0] == 200 and codes[-1] == 429
    finally:
        get_settings.cache_clear()
