"""Turn the comparison into suggested improvements to the owner's own business.

Every wording is a fixed template about the owner's own service, so collected text can never write an action. Nothing
here suggests fake reviews, attacking a competitor, approaching its customers or copying its material.
propose() only creates a *proposed* Issue: the owner approves it, then tasks and before/after work as always.
"""
from uuid import uuid4

from sqlalchemy.orm import Session

from cfi.db.models import Issue, Tenant
from cfi.services.competitor_analysis import LABEL, compare
from cfi.services.competitor_topics import TOPICS
from cfi.services.competitors import CompetitorError

MAX_ACTIONS = 5
MAX_LINKS = 10

# topic: (Arabic step, English step)
STEPS = {
    "speed": ("راجع وقت التحضير ساعة الزحمة، وزوّد فرد أو خط للطلبات السريعة.",
              "Time orders at peak hours, then add a person or a quick-order line."),
    "staff": ("درّب الفريق على الترحيب والرد على الشكوى، وخلي مسؤول وردية يتابع.",
              "Train the team on welcoming guests and handling complaints, with a shift lead following up."),
    "quality": ("ثبّت وصفة ومعايير لأكتر الأصناف طلباً، واعمل تذوق يومي قبل الفتح.",
                "Set a standard recipe for your best sellers and taste-check daily before opening."),
    "price": ("اعمل عرض قيمة واضح (كومبو أو حجم أصغر) ووضّح الأسعار في المنيو.",
              "Offer a clear value option (a combo or a smaller size) and show prices plainly on the menu."),
    "cleanliness": ("حط جدول نظافة كل ساعة للترابيزات والحمامات بتوقيع المسؤول.",
                    "Set an hourly cleaning checklist for tables and toilets, signed by the person in charge."),
    "comfort": ("راجع التكييف والصوت وتوزيع الكراسي في أوقات الزحمة.",
                "Review cooling, noise and seating layout at busy times."),
    "wifi": ("قوّي الواي فاي وزوّد فيش جنب الترابيزات.", "Strengthen the Wi-Fi and add sockets near tables."),
    "parking": ("وضّح أماكن الركن القريبة، وشوف اتفاق مع جراج جنبك.",
                "Show guests where to park nearby and look into an agreement with a local garage."),
    "delivery": ("راجع وقت التوصيل والتغليف مع مزود التوصيل.", "Review delivery time and packaging with your delivery provider."),
    "variety": ("جرّب صنفين جداد من عندك لمدة شهر وقيس الإقبال.", "Try two new items of your own for a month and measure demand."),
}


def _links(points: list[tuple[str, dict]]) -> list[dict]:
    out, seen = [], set()
    for name, e in points:
        key = (name, e.get("url") or e["item_id"])
        if key not in seen:
            seen.add(key)
            out.append({"competitor": name, "url": e.get("url"), "source": e.get("source"), "item_id": e["item_id"]})
    return out[:MAX_LINKS]


def _evidence(data: dict, topic: str, side: str, ids: set[str] | None = None) -> list[dict]:
    return _links([(c["name"], e) for c in data["competitors"] if ids is None or c["id"] in ids
                   for p in c[side] if p["topic"] == topic for e in p["evidence"]])


def _counts(s: dict, lang: str) -> str:
    return (f"{s['positive']} من {s['mentions']} إيجابي" if lang == "ar"
            else f"{s['positive']} of {s['mentions']} positive")


def _build(kind: str, topic: str, data: dict) -> dict:
    ar, en = TOPICS[topic][:2]
    step_ar, step_en = STEPS[topic]
    row = next(t for t in data["topics"] if t["topic"] == topic)
    mine = row["owner"]
    verdict = {"improve": "competitor_better", "keep": "owner_better"}.get(kind)
    ids = {c["id"] for c in row["competitors"] if c["verdict"] == verdict} if verdict else None
    shown = [c for c in row["competitors"] if c["opinion"]["status"] == "ok" and (ids is None or c["id"] in ids)]
    # Isolate each name, or a Latin one scrambles the numbers after it in Arabic text.
    vs_ar = "، ".join(f"\u2068{c['name']}\u2069: {_counts(c['opinion'], 'ar')}" for c in shown)
    vs_en = ", ".join(f"{c['name']}: {_counts(c['opinion'], 'en')}" for c in shown)
    own_ar = _counts(mine, "ar") if mine["status"] == "ok" else "لسه مفيش بيانات كفاية عنك"
    own_en = _counts(mine, "en") if mine["status"] == "ok" else "not enough data about you yet"
    if kind == "improve":
        title = f"حسّن {ar} · Improve: {en}"
        why_ar, why_en = "الناس بتمدح غيرك في النقطة دي أكتر منك.", "People praise others more than you on this."
        links = _evidence(data, topic, "strengths", ids)
    elif kind == "gap":
        title = f"اسبق السوق في {ar} · Lead the market on: {en}"
        why_ar, why_en = "الناس بتشتكي من النقطة دي في كل مكان اتقاس.", "People complain about this everywhere we measured."
        links = _evidence(data, topic, "weaknesses")
    else:
        title = f"حافظ على ميزتك في {ar} ووضّحها · Keep and show your strength: {en}"
        step_ar, step_en = ("ثبّت اللي ماشي صح كمعيار لكل الفروع، واذكره في صفحتك بكلامك إنت.",
                            "Make what works a standard in every branch, and mention it on your own page in your own words.")
        why_ar, why_en = "الناس بتمدحك في النقطة دي أكتر من غيرك.", "People praise you more than others on this."
        links = _evidence(data, topic, "weaknesses", ids)
    description = (f"{why_ar} إنت: {own_ar}. {vs_ar}. الاقتراح: {step_ar} ({LABEL['ar']})\n"
                   f"{why_en} You: {own_en}. {vs_en}. Suggested: {step_en} ({LABEL['en']})")
    # Resolving an action tells the customers in evidence_ids "it is fixed", so only the owner's own complaints go in.
    own_ids = row["owner_complaint_ids"] if kind != "keep" else []
    return {"key": f"competitor:{kind}:{topic}", "kind": kind, "topic": topic, "title": title,
            "description": description, "priority": "high" if kind == "improve" else "medium",
            "evidence_links": links, "own_evidence_ids": own_ids}


def _offers(data: dict) -> dict | None:
    links = _links([(c["name"], f) for c in data["competitors"] for f in c["features"]])
    if not links:
        return None
    return {"key": "competitor:offer:own", "kind": "offer", "topic": None, "priority": "low",
            "title": "جرّب عرض أو خدمة جديدة من عندك · Try a new offer or service of your own",
            "description": (f"المنافسين بيعلنوا عن {len(links)} عرض أو ميزة (شوف الروابط). اسأل عملاءك إيه اللي يفرق معاهم، "
                            f"وجرّب فكرة واحدة بتصميمك إنت لمدة شهر. ({LABEL['ar']})\n"
                            f"Competitors advertise {len(links)} offers or features (see the links). Ask your customers what "
                            f"matters to them and try one idea of your own design for a month. ({LABEL['en']})"),
            "evidence_links": links, "own_evidence_ids": []}


def build_actions(data: dict) -> list[dict]:
    """Up to five, strongest first. Fewer than two grounded ones is reported as is, never padded."""
    picked: list[tuple[str, str]] = []
    gaps = {g["topic"] for g in data["gaps"]}
    for kind, found, cap in (("improve", data["competitor_better"], 3), ("gap", data["gaps"], 2),
                             ("keep", data["owner_better"], 2)):
        topics = list(dict.fromkeys(f["topic"] for f in found if kind == "gap" or f["topic"] not in gaps))
        used = {t for _, t in picked}
        picked += [(kind, t) for t in topics if t not in used][:cap]
    actions = [_build(kind, topic, data) for kind, topic in picked]
    offers = _offers(data) if data["status"] == "ok" else None
    return actions[:MAX_ACTIONS - 1] + [offers] if offers else actions[:MAX_ACTIONS]


def _open_issues(db: Session, tenant_id: str) -> dict[str, Issue]:
    """An open or rejected action is not suggested again. A finished one may come back if the gap is still there."""
    rows = db.query(Issue).filter(Issue.tenant_id == tenant_id, Issue.origin.like("competitor:%")).all()
    return {r.origin: r for r in rows if r.status not in ("resolved", "closed")}


def suggest_actions(db: Session, tenant_id: str) -> dict:
    data = compare(db, tenant_id)
    existing = _open_issues(db, tenant_id)
    items = [{**a, "issue_id": existing[a["key"]].id if a["key"] in existing else None,
              "state": existing[a["key"]].approval_status if a["key"] in existing else "suggested"}
             for a in build_actions(data)]
    return {"status": data["status"], "label": LABEL, "minimums": data["minimums"], "actions": items}


def propose(db: Session, tenant_id: str, keys: list[str]) -> list[Issue]:
    """Create proposed actions from current evidence. Repeating the call creates nothing new."""
    db.query(Tenant).filter_by(id=tenant_id).with_for_update().one_or_none()  # one proposer at a time
    available = {a["key"]: a for a in suggest_actions(db, tenant_id)["actions"]}
    created = []
    for key in dict.fromkeys(keys):
        action = available.get(key)
        if action is None:
            raise CompetitorError("unknown_or_outdated_action")
        if action["issue_id"]:
            continue
        issue = Issue(id=str(uuid4()), tenant_id=tenant_id, title=action["title"][:240], owner="Rafiq",
                      description=action["description"], priority=action["priority"], approval_status="proposed",
                      evidence_ids=action["own_evidence_ids"], origin=key, evidence_links=action["evidence_links"])
        db.add(issue)
        created.append(issue)
    db.flush()
    return created
