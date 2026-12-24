"""Render the Rafiq card in a real browser inside a minimal MCP Apps host: handshake, tool result, logo click.

This proves the view's side of the MCP Apps protocol. It does not replace testing inside ChatGPT or Claude,
which needs a deployed HTTPS MCP server and the owner's account (see docs/product/RAFIQ_MCP_APPS.md).
"""
import shutil
from pathlib import Path

import pytest

from cfi.services import mcp_cards

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
playwright = pytest.importorskip("playwright.sync_api")
HOST = Path(__file__).resolve().parent / "fixtures" / "mcp_apps_host.html"
pytestmark = pytest.mark.skipif(not CHROME, reason="needs a local Chrome or Chromium")


def _render(result, shot=None, width=760):
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME)
        page = browser.new_page(viewport={"width": width, "height": 1000})
        page.set_content(HOST.read_text(encoding="utf-8"))
        page.evaluate("([html, result]) => window.loadCard(html, result)", [mcp_cards.card_html(), result])
        frame = page.frame_locator("#view")
        frame.locator(".head").wait_for(timeout=5000)
        text = frame.locator("#card").inner_text()
        if shot:
            page.screenshot(path=shot, full_page=True)
        frame.locator(".logo").click()
        page.wait_for_function("window.hostLog.some(m => m.method === 'ui/open-link')", timeout=5000)
        log = page.evaluate("window.hostLog")
        browser.close()
        return text, log


def test_feedback_card_renders_and_logo_asks_host_to_open_the_platform(tmp_path):
    result = mcp_cards._result({
        "card": "feedback", "language": "ar", "identity": mcp_cards._identity("feedback-intelligence", "ar"),
        "capability": "Feedback Intelligence", "title": "نتائج آراء العملاء",
        "items": [{"problem": "تأخير الطلبات وقت الغدا", "evidence": "12 رأي من آراء عملائك",
                   "action": "خط للطلبات السريعة من 12 لـ 3", "measure": "متوسط وقت التحضير", "status": "proposed"}],
        "note": "<img src=x onerror=alert(1)>"})
    text, log = _render(result, shot=str(tmp_path / "card.png"))
    assert "◆ رفيق | Feedback Intelligence" in text and "تأخير الطلبات وقت الغدا" in text
    assert "<img src=x onerror=alert(1)>" in text  # shown as text, not executed
    methods = [m.get("method") for m in log]
    assert methods[:2] == ["ui/initialize", "ui/notifications/initialized"]
    assert "ui/notifications/size-changed" in methods
    link = next(m for m in log if m.get("method") == "ui/open-link")
    assert link["params"]["url"] == result["structuredContent"]["identity"]["destination"]


@pytest.mark.parametrize("card", ["rd", "action", "identity"])
def test_other_cards_render_with_signature(card):
    sc = {"card": card, "language": "en", "identity": mcp_cards._identity({"rd": "rd", "action": "business-improvement",
                                                                           "identity": None}[card], "en"),
          "title": "t", "items": []}
    if card == "rd":
        sc["items"] = [{"problem": "Slow lunch", "proposed_action": "Quick line", "measurement": "minutes",
                        "sources": [{"title": "Worth the wait", "year": 2018, "doi": "10.1016/x", "verified": True}],
                        "experiment": {"hypothesis": "faster", "duration": "2 weeks"}}]
    if card == "action":
        sc["items"] = [{"title": "Quick line", "steps": ["Open at 12"], "metric": "minutes", "baseline": 14,
                        "target": 10, "outcome": None, "status": "awaiting_outcome", "verified": False}]
    text, _ = _render(mcp_cards._result(sc), width=380)
    assert sc["identity"]["signature"] in text and "Powered by CFI" in text
