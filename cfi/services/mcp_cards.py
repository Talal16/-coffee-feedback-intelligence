"""Rafiq branded cards for MCP Apps hosts (ChatGPT, Claude and other hosts that support the MCP Apps extension).

Each card tool returns:
- `structuredContent` for the card view (ui://rafiq/card.html), which draws the Rafiq header with a clickable logo
  that asks the host to open the Rafiq platform (`ui/open-link`), and
- a Markdown text fallback in `content` for hosts that do not render UI.

Data protection: card tools read only the token's tenant, never return customer feedback text (only counts and
the owner's own action titles/descriptions), and write nothing. The R&D card only displays what the caller passes in;
sources not marked verified by the Rafiq R&D script are shown as unverified.
"""
from __future__ import annotations

import base64
import re
from pathlib import Path

from sqlalchemy.orm import Session

from cfi.db.models import ActionTask, Issue
from cfi.services import rafiq
from cfi.services.outcome_verification import verify_outcome
from cfi.services.rafiq_identity_data import IDENTITY

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "mcp_apps"
CARD_URI = "ui://rafiq/card.html"
MIME = "text/html;profile=mcp-app"
FALLBACK_DESTINATION = "https://github.com/Talal16/-coffee-feedback-intelligence"
_DOI = re.compile(r"^10\.\d{4,9}/\S{1,200}$")
_BANNED = re.compile(r"layoff|lay off|headcount reduction|تسريح", re.I)


def destination() -> str:
    """The platform URL: the founder-confirmed canonical one, else a verified public Rafiq destination."""
    return IDENTITY.get("platform_url") or FALLBACK_DESTINATION


def card_html() -> str:
    mark = base64.b64encode((ASSETS / "rafiq-mark.svg").read_bytes()).decode()
    return (ASSETS / "rafiq-card.html").read_text(encoding="utf-8").replace(
        "__RAFIQ_MARK__", f"data:image/svg+xml;base64,{mark}")


RESOURCE = {
    "uri": CARD_URI, "name": "rafiq-card", "title": "Rafiq card", "mimeType": MIME,
    "description": "Rafiq branded card: identity, feedback results, R&D solutions or action plan.",
    "_meta": {"ui": {"csp": {"connectDomains": [], "resourceDomains": []}, "prefersBorder": False}},
}
_UI_META = {"ui": {"resourceUri": CARD_URI}, "openai/outputTemplate": CARD_URI}
_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_LANG = {"type": "string", "enum": ["ar", "en"], "default": "ar"}

TOOLS = [
    {"name": "show_rafiq", "title": "Rafiq",
     "description": "Show the Rafiq identity card with a link to the Rafiq platform. No business data.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {"language": _LANG}}},
    {"name": "show_feedback_results", "title": "Rafiq Feedback Intelligence results",
     "description": "A card with the business's open problems: the problem, the evidence (counts of the owner's own "
                    "feedback, never customer text) and the proposed action with its measure.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {"language": _LANG}}},
    {"name": "show_action_plan", "title": "Rafiq action plan",
     "description": "A card with approved improvement actions: implementation steps, success measure, baseline, "
                    "target and the measured outcome (a correlation, not a proven cause).",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {"language": _LANG}}},
    {"name": "show_rd_solutions", "title": "Rafiq R&D solutions",
     "description": "Display one to three Rafiq R&D solution cards produced by the rafiq-rd research script "
                    "(scripts/research.py). Shows each source as verified or unverified. Writes and stores nothing.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["cards"], "properties": {
         "language": _LANG,
         "cards": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object"}},
         "sources": {"type": "array", "maxItems": 30, "items": {"type": "object"}}}}},
]
# Public, data-free endpoint only: displays X-Ray cards the owner's own agent produced on their computer.
SHOW_FEEDBACK_CARDS = {
    "name": "show_feedback_cards", "title": "Rafiq Feedback Intelligence cards",
    "description": "Display the result cards from a local Rafiq X-Ray run (report.json -> cards): problem, evidence "
                   "counts, proposed action, measure and the R&D offer. Displays only; nothing is stored or sent on.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["cards"], "properties": {
        "language": _LANG, "cards": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object"}}}},
}
for _tool in [*TOOLS, SHOW_FEEDBACK_CARDS]:
    _tool["annotations"] = _READ_ONLY
    _tool["_meta"] = _UI_META
NAMES = {t["name"] for t in TOOLS}
PUBLIC_TOOLS = [t for t in TOOLS if t["name"] in ("show_rafiq", "show_rd_solutions")] + [SHOW_FEEDBACK_CARDS]
PUBLIC_NAMES = {t["name"] for t in PUBLIC_TOOLS}


def _identity(product: str, language: str) -> dict:
    return {"header": rafiq.header(product, language), "signature": rafiq.signature(product, language),
            "destination": destination(), "attribution": rafiq.ATTRIBUTION, "version": rafiq.IDENTITY_VERSION}


def _text(sc: dict) -> str:
    """Markdown fallback for hosts that do not render the card."""
    ident, lang = sc["identity"], sc["language"]
    lines = [f"[{ident['header']}]({ident['destination']})", ""]
    if sc.get("title"):
        lines += [f"**{sc['title']}**", ""]
    labels = {"ar": ("المشكلة", "الدليل", "الحل المقترح", "القياس", "خطوات", "الهدف", "النتيجة", "المراجع"),
              "en": ("Problem", "Evidence", "Proposed action", "Measure", "Steps", "Target", "Outcome", "Sources")}[lang]
    for it in sc.get("items", []):
        if sc["card"] == "feedback":
            lines += [f"- **{labels[0]}:** {it['problem']}", f"  - {labels[1]}: {it['evidence']}",
                      f"  - {labels[2]}: {it['action'] or '-'}", f"  - {labels[3]}: {it['measure'] or '-'}"]
        elif sc["card"] == "action":
            lines += [f"- **{it['title']}** ({it['status']})", f"  - {labels[4]}: " + "; ".join(it["steps"] or ["-"]),
                      f"  - {labels[3]}: {it['metric'] or '-'} · {labels[5]}: {it['target'] or '-'} · "
                      f"{labels[6]}: {it['outcome'] or '-'}"]
        elif sc["card"] == "rd":
            def pick(v):
                return v.get(lang) or v.get("en") or v.get("ar") if isinstance(v, dict) else v
            lines += [f"- **{labels[0]}:** {pick(it.get('problem'))}", f"  - {labels[2]}: {pick(it.get('proposed_action'))}",
                      f"  - {labels[3]}: {pick(it.get('measurement'))}",
                      f"  - {labels[7]}: " + "; ".join(
                          f"{s['title']} ({'DOI verified' if s['verified'] else 'DOI NOT VERIFIED'})" for s in it["sources"])]
    if sc.get("note"):
        lines += ["", f"_{sc['note']}_"]
    lines += ["", ident["signature"], rafiq.ATTRIBUTION]
    return "\n".join(lines)


def _result(sc: dict) -> dict:
    return {"content": [{"type": "text", "text": _text(sc)}], "structuredContent": sc,
            "_meta": {"rafiq/identity_version": rafiq.IDENTITY_VERSION}}


def show_rafiq(language: str) -> dict:
    sc = {"card": "identity", "language": language, "identity": _identity(None, language),
          "title": rafiq.PROMISE_AR if language != "en" else IDENTITY["promise"]["en"], "items": []}
    return _result(sc)


def show_feedback_results(db: Session, tenant_id: str, language: str) -> dict:
    ar = language != "en"
    issues = (db.query(Issue).filter(Issue.tenant_id == tenant_id, Issue.status.notin_(("resolved", "closed")))
              .order_by(Issue.created_at.desc()).limit(5).all())
    items = []
    for issue in issues:
        n = len(issue.evidence_ids or [])
        items.append({
            "problem": issue.title,
            "evidence": (f"{n} رأي من آراء عملائك" if ar else f"{n} of your customers' opinions") if n else
                        ("مفيش آراء مربوطة لسه" if ar else "no linked opinions yet"),
            "action": (issue.description or "")[:400],
            "measure": issue.metric_name or "",
            "status": issue.approval_status,
        })
    sc = {"card": "feedback", "language": language, "identity": _identity("feedback-intelligence", language),
          "capability": "Feedback Intelligence", "title": "نتائج آراء العملاء" if ar else "Customer feedback results",
          "items": items,
          "note": "الأرقام من بيانات نشاطك فقط، ونص آراء العملاء مش بيتعرض هنا." if ar else
                  "Counts come from your own business data only; customer review text is never shown here."}
    return _result(sc)


def show_action_plan(db: Session, tenant_id: str, language: str) -> dict:
    ar = language != "en"
    issues = (db.query(Issue).filter_by(tenant_id=tenant_id, approval_status="approved")
              .order_by(Issue.created_at.desc()).limit(5).all())
    items = []
    for issue in issues:
        tasks = db.query(ActionTask).filter_by(tenant_id=tenant_id, issue_id=issue.id).all()
        steps = [f"{t.title} ({t.branch_id}, {t.assigned_role}): {t.status}" for t in tasks][:8]
        check = verify_outcome(issue)
        items.append({
            "title": issue.title, "steps": steps, "metric": issue.metric_name or "",
            "baseline": issue.baseline_value, "target": issue.target_value, "outcome": issue.outcome_value,
            "status": check["status"], "verified": check["status"] == "target_met",
        })
    sc = {"card": "action", "language": language, "identity": _identity("business-improvement", language),
          "capability": "Business Improvement", "title": "خطة التنفيذ" if ar else "Action plan", "items": items,
          "note": "قبل/بعد = ارتباط مش إثبات سبب." if ar else "Before/after is a correlation, not a proven cause."}
    return _result(sc)


def _clean(value, limit: int = 600):
    if isinstance(value, dict):
        return {str(k)[:40]: _clean(v, limit) for k, v in list(value.items())[:15]}
    if isinstance(value, list):
        return [_clean(v, limit) for v in value[:10]]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return str(value)[:limit]


def show_rd_solutions(cards: list, sources: list | None, language: str) -> dict:
    """Validate and display R&D solution cards. Sources keep their verification state; nothing is fetched or stored."""
    from cfi.services.mcp_server import RpcError  # local import: mcp_server imports this module

    if not isinstance(cards, list) or not 1 <= len(cards) <= 3:
        raise RpcError(-32602, "cards: give one to three solution cards")
    by_id = {}
    for s in sources or []:
        if isinstance(s, dict) and s.get("id"):
            doi = str(s.get("doi") or "").lower()
            by_id[str(s["id"])[:20]] = {
                "title": str(s.get("title") or "")[:240], "year": s.get("year") if isinstance(s.get("year"), int) else None,
                "doi": doi if _DOI.match(doi) else None,
                "verified": s.get("verified") == "verified" and not s.get("retracted") and bool(_DOI.match(doi)),
            }
    items = []
    for card in cards:
        if not isinstance(card, dict):
            raise RpcError(-32602, "cards: each card must be an object")
        if _BANNED.search(str(card)):
            raise RpcError(-32602, "cards: staff cuts are not a Rafiq success metric")
        refs = [str(r)[:20] for r in (card.get("evidence") or [])][:10]
        item = {k: _clean(card.get(k)) for k in ("problem", "research_insight", "proposed_action", "cost", "effort",
                                                 "measurement", "next_step", "experiment")}
        item["sources"] = [by_id.get(r, {"title": r, "year": None, "doi": None, "verified": False}) for r in refs]
        items.append(item)
    unverified = sum(not s["verified"] for it in items for s in it["sources"])
    ar = language != "en"
    note = ("المراجع المعلّمة «غير متحقق منه» لم يتم التحقق منها بسكربت Rafiq R&D؛ لا تعتمد عليها." if ar else
            "Sources marked unverified were not checked by the Rafiq R&D script; do not rely on them.") \
        if unverified else ("كل المراجع موجودة ومتحقق منها بالـ DOI؛ ده مش معناه إن كل ادعاء اتراجع." if ar else
                            "Every source exists and was checked by DOI; that does not mean each claim was reviewed.")
    sc = {"card": "rd", "language": language, "identity": _identity("rd", language), "capability": "Rafiq R&D",
          "title": "حلول Rafiq R&D" if ar else "Rafiq R&D solutions", "items": items, "note": note}
    return _result(sc)


def show_feedback_cards(cards: list, language: str) -> dict:
    """Display X-Ray result cards passed in by the owner's agent. Only counts and fixed wording are shown."""
    from cfi.services.mcp_server import RpcError

    if not isinstance(cards, list) or not 1 <= len(cards) <= 3:
        raise RpcError(-32602, "cards: give one to three X-Ray cards")
    ar, items = language != "en", []
    for card in cards:
        if not isinstance(card, dict):
            raise RpcError(-32602, "cards: each card must be an object")
        ev = card.get("evidence") if isinstance(card.get("evidence"), dict) else {}
        complaints, opinions = ev.get("complaints"), ev.get("opinions")
        if not all(isinstance(x, int) and x >= 0 for x in (complaints, opinions)):
            raise RpcError(-32602, "cards: evidence needs whole-number complaints and opinions")

        def pick(value):
            value = value if isinstance(value, dict) else {}
            return str(value.get(language) or value.get("en") or value.get("ar") or "")[:400]
        rd = isinstance(card.get("rd_offer"), dict) and card["rd_offer"].get("recommended") is True
        items.append({"problem": pick(card.get("problem")),
                      "evidence": (f"{complaints} شكوى من {opinions} رأي" if ar else
                                   f"{complaints} complaints in {opinions} opinions"),
                      "action": pick(card.get("action")), "measure": pick(card.get("measure")),
                      "status": ("ينفع Rafiq R&D" if ar else "Rafiq R&D worth offering") if rd else "proposed"})
    sc = {"card": "feedback", "language": language, "identity": _identity("feedback-intelligence", language),
          "capability": "Feedback Intelligence", "title": "نتائج آراء العملاء" if ar else "Customer feedback results",
          "items": items,
          "note": "التحليل اتعمل على جهازك؛ الكارت بيعرض الأرقام بس." if ar else
                  "The analysis ran on your computer; this card shows counts only."}
    return _result(sc)


def call(db: Session, tenant_id: str, name: str, args: dict) -> dict:
    language = "en" if args.get("language") == "en" else "ar"
    if name == "show_rafiq":
        return show_rafiq(language)
    if name == "show_feedback_results":
        return show_feedback_results(db, tenant_id, language)
    if name == "show_action_plan":
        return show_action_plan(db, tenant_id, language)
    if name == "show_feedback_cards":
        return show_feedback_cards(args.get("cards"), language)
    return show_rd_solutions(args.get("cards"), args.get("sources"), language)
