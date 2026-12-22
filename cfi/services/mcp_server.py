"""Rafiq as an advisor: a read-only MCP server (Streamable HTTP, JSON responses) over one tenant's data.

- Authenticated with a per-tenant MCP token (an API key with the `cfi_mcp_` prefix and the viewer role).
  The token decides the tenant; no tool takes a tenant argument, so a client cannot reach another tenant.
- Every tool only reads. Nothing here writes, approves, or sends.
- Customer feedback and competitor opinion text are never returned, only counts, ratings, links and the analysis
  summary, so imported text cannot reach the client's model as instructions.
- The server instructions and prompts carry Rafiq's persona and the attribution line.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from cfi.db.models import ActionTask, AnalysisRun, BusinessBranch, Feedback, Issue, Tenant
from cfi.services import mcp_cards, rafiq
from cfi.services.action_measurement import measure_branch
from cfi.services.competitor_actions import suggest_actions
from cfi.services.competitor_analysis import compare
from cfi.services.competitors import list_records
from cfi.services.growth_intelligence import record_server_event

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "cfi-rafiq", "title": rafiq.DISPLAY_NAME, "version": "1.0.0",
               "description": f"{rafiq.header()} — {rafiq.PROMISE_AR} (identity v{rafiq.IDENTITY_VERSION})"}
TOKEN_PREFIX = "cfi_mcp_"

_NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}
_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

TOOLS = [
    {"name": "list_branches", "title": "Branches",
     "description": "The business's branches with feedback count and average rating over the last 30 days.",
     "inputSchema": _NO_ARGS},
    {"name": "get_insights", "title": "Latest insights",
     "description": "The latest analysis of validated feedback: records covered, rating distribution, frequent "
                    "terms and the analysis limitations. Frequent terms are not causes.",
     "inputSchema": _NO_ARGS},
    {"name": "get_trends", "title": "Rating trends",
     "description": "Weekly feedback count and average rating, per branch or for the whole business.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
         "weeks": {"type": "integer", "minimum": 1, "maximum": 26, "default": 8},
         "branch_id": {"type": "string", "maxLength": 100}}}},
    {"name": "get_improvement_status", "title": "Improvement status",
     "description": "Every improvement action with its owner approval, status, branch tasks and the before/after "
                    "result per branch (a correlation, not a proven cause).",
     "inputSchema": _NO_ARGS},
    {"name": "get_report", "title": "Rafiq report",
     "description": "A short owner report: branches, latest insights, open and finished improvements.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
         "language": {"type": "string", "enum": ["ar", "en"], "default": "ar"}}}},
    {"name": "list_competitors", "title": "Competitors",
     "description": "Competitors Rafiq suggested or the owner added, with area, links and status. Only the owner "
                    "confirms one, in the dashboard.",
     "inputSchema": _NO_ARGS},
    {"name": "compare_competitors", "title": "Comparison with competitors",
     "description": "Where the business is better, where a competitor is better, and gaps nobody serves, with sample "
                    "counts. Public opinion, not verified fact. Says not_enough_data below the minimum.",
     "inputSchema": _NO_ARGS},
    {"name": "get_competitor_actions", "title": "Suggested actions from the comparison",
     "description": "Up to five suggested improvements to the owner's own business with evidence links. Nothing is "
                    "created: the owner sends and approves them in the dashboard.",
     "inputSchema": _NO_ARGS},
]
for _tool in TOOLS:
    _tool["annotations"] = _READ_ONLY
TOOLS += mcp_cards.TOOLS  # branded MCP Apps cards; they carry their own _meta.ui and annotations

PROMPTS = [
    {"name": "weekly_report", "title": "Weekly report from Rafiq",
     "description": "Rafiq's weekly report for the owner.",
     "arguments": [{"name": "language", "description": "ar or en", "required": False}]},
    {"name": "what_to_fix_first", "title": "What should I fix first?",
     "description": "Rafiq ranks the problems to fix first, with evidence counts.",
     "arguments": [{"name": "language", "description": "ar or en", "required": False}]},
]


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _validated(db: Session, tenant_id: str):
    return db.query(Feedback).filter(Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated")


def _stats(rows) -> dict:
    ratings = [r.rating for r in rows if r.rating is not None]
    return {"count": len(rows), "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None}


def list_branches(db: Session, tenant_id: str) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=30)
    rows = _validated(db, tenant_id).filter(Feedback.occurred_at >= since).all()
    branches = db.query(BusinessBranch).filter_by(tenant_id=tenant_id).order_by(BusinessBranch.id).all()
    return {"branches": [{"id": b.id, "name": b.name, "active": b.active,
                          "last_30_days": _stats([r for r in rows if r.branch_id == b.id])} for b in branches]}


def get_insights(db: Session, tenant_id: str) -> dict:
    run = (db.query(AnalysisRun).filter_by(tenant_id=tenant_id, status="completed")
           .order_by(AnalysisRun.created_at.desc()).first())
    if run is None:
        return {"status": "no_analysis_yet"}
    result = run.result or {}
    return {"status": "ok", "created_at": run.created_at.isoformat(), "provider": run.provider,
            "records_covered": run.records_covered,
            "rating_distribution": result.get("rating_distribution", {}),
            "frequent_terms": result.get("frequent_terms", [])[:10],
            "limitations": result.get("limitations", [])}


def get_trends(db: Session, tenant_id: str, weeks: int = 8, branch_id: str | None = None) -> dict:
    weeks = max(1, min(int(weeks), 26))
    now = datetime.now(timezone.utc)
    query = _validated(db, tenant_id).filter(Feedback.occurred_at >= now - timedelta(weeks=weeks))
    if branch_id:
        query = query.filter(Feedback.branch_id == branch_id)
    rows = query.all()
    series = []
    for i in range(weeks, 0, -1):
        start, end = now - timedelta(weeks=i), now - timedelta(weeks=i - 1)
        bucket = [r for r in rows if start <= _aware(r.occurred_at) < end]
        series.append({"week_start": start.date().isoformat(), **_stats(bucket)})
    return {"branch_id": branch_id, "weeks": series}


def get_improvement_status(db: Session, tenant_id: str) -> dict:
    issues = db.query(Issue).filter_by(tenant_id=tenant_id).order_by(Issue.created_at.desc()).limit(50).all()
    out = []
    for issue in issues:
        tasks = db.query(ActionTask).filter_by(tenant_id=tenant_id, issue_id=issue.id).all()
        branches = sorted({t.branch_id for t in tasks})
        out.append({
            "id": issue.id, "title": issue.title, "priority": issue.priority, "status": issue.status,
            "approval_status": issue.approval_status, "evidence_count": len(issue.evidence_ids or []),
            "tasks": {s: sum(1 for t in tasks if t.status == s) for s in ("todo", "done", "verified")},
            "before_after": {b: {k: v for k, v in measure_branch(db, tenant_id, issue.id, b).items()
                                 if k in ("status", "before", "after", "delta_avg_rating", "source_comparison")} for b in branches},
        })
    return {"actions": out, "note": "Before/after is a correlation with the action, not a proven cause."}


def get_report(db: Session, tenant_id: str, language: str = "ar") -> str:
    ar = language != "en"
    tenant = db.get(Tenant, tenant_id)
    branches = list_branches(db, tenant_id)["branches"]
    insights = get_insights(db, tenant_id)
    actions = get_improvement_status(db, tenant_id)["actions"]
    lines = [rafiq.header(language=language),
             f"{'تقرير رفيق' if ar else 'Rafiq report'} · {tenant.name if tenant else tenant_id}", ""]
    lines.append("الفروع (آخر 30 يوم):" if ar else "Branches (last 30 days):")
    for b in branches:
        s = b["last_30_days"]
        lines.append(f"- {b['name']}: {s['count']} {'رأي' if ar else 'reviews'}, "
                     f"{'متوسط' if ar else 'avg'} {s['avg_rating'] if s['avg_rating'] is not None else '-'}")
    if insights.get("status") == "ok":
        terms = ", ".join(t["term"] for t in insights["frequent_terms"][:5])
        lines += ["", ("أكثر الكلمات تكراراً: " if ar else "Frequent terms: ") + (terms or "-")]
    open_actions = [a for a in actions if a["status"] not in ("resolved", "closed")]
    done_actions = [a for a in actions if a["status"] in ("resolved", "closed")]
    lines += ["", ("إجراءات مفتوحة:" if ar else "Open actions:") + f" {len(open_actions)}"]
    for a in open_actions[:5]:
        waiting = a["approval_status"] == "proposed"
        state = ("مستني موافقتك" if ar else "waiting for your approval") if waiting else a["approval_status"]
        lines.append(f"- {a['title']} ({state})")
    lines.append(("إجراءات اتقفلت:" if ar else "Finished actions:") + f" {len(done_actions)}")
    for a in done_actions[:5]:
        results = ", ".join(f"{b}: {r['status']}" for b, r in a["before_after"].items()) or "-"
        lines.append(f"- {a['title']} → {results}")
    lines += ["", "قبل/بعد = ارتباط مش إثبات سبب." if ar else "Before/after is a correlation, not a proven cause."]
    return rafiq.sign("\n".join(lines), language=language)


def list_competitors(db: Session, tenant_id: str) -> dict:
    return {"competitors": [{"name": c.name, "area": c.area, "type": c.business_type, "price_level": c.price_level,
                             "status": c.status, "links": c.links, "evidence_links": c.evidence_links}
                            for c in list_records(db, tenant_id)]}


def _urls(evidence: list[dict]) -> list[str]:
    return list(dict.fromkeys(e["url"] for e in evidence if e.get("url")))


def compare_competitors(db: Session, tenant_id: str) -> dict:
    """The comparison without any collected wording: offers are counted by topic, sources become links."""
    data = compare(db, tenant_id)
    for c in data["competitors"]:
        for side in ("strengths", "weaknesses"):
            c[side] = [{**p, "evidence": _urls(p["evidence"])} for p in c[side]]
        features = c.pop("features")
        c["offers_or_features"] = {"count": len(features), "links": _urls(features),
                                   "topics": sorted({t for f in features for t in f["topics"]})}
        c["sources"] = len(c["sources"])
    for topic in data["topics"]:
        topic.pop("owner_complaint_ids")
    return data


def get_competitor_actions(db: Session, tenant_id: str) -> dict:
    data = suggest_actions(db, tenant_id)
    data["actions"] = [{**{k: a[k] for k in ("key", "title", "description", "priority", "state")},
                        "evidence_links": _urls(a["evidence_links"])} for a in data["actions"]]
    return {**data, "note": "Read-only. The owner sends and approves these in the dashboard, Competitors tab."}


def _text(payload) -> dict:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, default=str)
    return {"content": [{"type": "text", "text": text}], "isError": False}


def call_tool(db: Session, tenant_id: str, name: str, args: dict) -> dict:
    if not isinstance(args, dict):
        raise RpcError(-32602, "arguments must be an object")
    if name == "list_branches":
        return _text(list_branches(db, tenant_id))
    if name == "get_insights":
        return _text(get_insights(db, tenant_id))
    if name == "get_trends":
        weeks = args.get("weeks", 8)
        branch_id = args.get("branch_id")
        if isinstance(weeks, bool) or not isinstance(weeks, int) or not 1 <= weeks <= 26:
            raise RpcError(-32602, "weeks must be an integer from 1 to 26")
        if branch_id is not None and (not isinstance(branch_id, str) or len(branch_id) > 100):
            raise RpcError(-32602, "branch_id must be a short string")
        return _text(get_trends(db, tenant_id, weeks, branch_id))
    if name == "get_improvement_status":
        return _text(get_improvement_status(db, tenant_id))
    if name == "get_report":
        language = args.get("language", "ar")
        if language not in ("ar", "en"):
            raise RpcError(-32602, "language must be ar or en")
        return _text(get_report(db, tenant_id, language))
    if name == "list_competitors":
        return _text(list_competitors(db, tenant_id))
    if name == "compare_competitors":
        return _text(compare_competitors(db, tenant_id))
    if name == "get_competitor_actions":
        return _text(get_competitor_actions(db, tenant_id))
    if name in mcp_cards.NAMES:
        if args.get("language", "ar") not in ("ar", "en"):
            raise RpcError(-32602, "language must be ar or en")
        return mcp_cards.call(db, tenant_id, name, args)
    raise RpcError(-32602, f"Unknown tool: {name}")


def get_prompt(name: str, args: dict) -> dict:
    language = (args or {}).get("language", "ar")
    reply_in = "Egyptian Arabic" if language != "en" else "English"
    if name == "weekly_report":
        ask = ("Call get_report and get_trends, then write my weekly report: what got better, what got worse, "
               "and the one thing to do this week.")
    elif name == "what_to_fix_first":
        ask = ("Call get_insights and get_improvement_status, then rank what I should fix first, with the "
               "evidence counts, and say which actions are waiting for my approval.")
    else:
        raise RpcError(-32602, f"Unknown prompt: {name}")
    return {"description": f"{rafiq.DISPLAY_NAME}: {name}",
            "messages": [{"role": "user", "content": {"type": "text", "text":
                          f"{rafiq.PERSONA}\n\n{ask} Reply in {reply_in}."}}]}


PUBLIC_INSTRUCTIONS = (
    f"You are {rafiq.DISPLAY_NAME}. This public Rafiq server has no business data: it only displays Rafiq cards "
    "from results the user's own agent produced (a local X-Ray report or Rafiq R&D solution cards). Never pass "
    "customer names, phone numbers or review text to it. Use the Rafiq header and signature from the cards. "
    f"End every report with the line: {rafiq.ATTRIBUTION}")


def handle_public(message: dict) -> dict | None:
    """The public, data-free MCP endpoint: card tools that display what the caller passes in. No tenant, no DB."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    method, params, msg_id = message["method"], message.get("params") or {}, message["id"]
    try:
        if not isinstance(params, dict):
            raise RpcError(-32602, "params must be an object")
        if method == "initialize":
            requested = params.get("protocolVersion")
            result = {"protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                      "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}},
                      "serverInfo": {**SERVER_INFO, "name": "cfi-rafiq-public"},
                      "instructions": PUBLIC_INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": mcp_cards.PUBLIC_TOOLS}
        elif method == "tools/call":
            name, args = params.get("name", ""), params.get("arguments") or {}
            if name not in mcp_cards.PUBLIC_NAMES:
                raise RpcError(-32602, f"Unknown tool: {name}")
            if not isinstance(args, dict) or args.get("language", "ar") not in ("ar", "en"):
                raise RpcError(-32602, "arguments must be an object; language must be ar or en")
            result = mcp_cards.call(None, "", name, args)
        elif method == "resources/list":
            result = {"resources": [mcp_cards.RESOURCE]}
        elif method == "resources/read":
            if params.get("uri") != mcp_cards.CARD_URI:
                raise RpcError(-32602, "Unknown resource")
            result = {"contents": [{"uri": mcp_cards.CARD_URI, "mimeType": mcp_cards.MIME,
                                    "text": mcp_cards.card_html(), "_meta": mcp_cards.RESOURCE["_meta"]}]}
        else:
            raise RpcError(-32601, f"Method not found: {method}")
    except RpcError as exc:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": exc.code, "message": exc.message}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def handle(db: Session, tenant_id: str, message: dict) -> dict | None:
    """Handle one JSON-RPC message. Returns the response, or None for a notification."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    method, params = message["method"], message.get("params") or {}
    if "id" not in message:
        return None  # notifications (e.g. notifications/initialized) need no answer
    msg_id = message["id"]
    try:
        if not isinstance(params, dict):
            raise RpcError(-32602, "params must be an object")
        if method == "initialize":
            requested = params.get("protocolVersion")
            result = {
                "protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False},
                                 "resources": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": rafiq.PERSONA,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            result = call_tool(db, tenant_id, params.get("name", ""), params.get("arguments") or {})
            record_server_event(db, "skill_invoked", source_platform="mcp", tenant_id=tenant_id)
        elif method == "resources/list":
            result = {"resources": [mcp_cards.RESOURCE]}
        elif method == "resources/read":
            if params.get("uri") != mcp_cards.CARD_URI:
                raise RpcError(-32602, "Unknown resource")
            result = {"contents": [{"uri": mcp_cards.CARD_URI, "mimeType": mcp_cards.MIME,
                                    "text": mcp_cards.card_html(), "_meta": mcp_cards.RESOURCE["_meta"]}]}
        elif method == "prompts/list":
            result = {"prompts": PROMPTS}
        elif method == "prompts/get":
            result = get_prompt(params.get("name", ""), params.get("arguments") or {})
        else:
            raise RpcError(-32601, f"Method not found: {method}")
    except RpcError as exc:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": exc.code, "message": exc.message}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}
