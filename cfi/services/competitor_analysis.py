"""Compare the owner with confirmed competitors on public opinion. Reads only; writes nothing.

The owner's side is their own validated feedback, read here and never changed. The competitors' side comes from
competitor_items. Below the minimum samples the answer is "not enough data", never a guess.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from cfi.db.models import Competitor, CompetitorItem, Feedback
from cfi.services.competitor_topics import TOPICS, classify, topics_in

MIN_OPINIONS = 10       # per business before anything is said about it
MIN_TOPIC_MENTIONS = 3  # per topic and business
STRONG, WEAK = 0.6, 0.4
BETTER_BY = 0.2
WINDOW_DAYS = 365
MAX_EVIDENCE = 5
LABEL = {"en": "Public opinion, not verified fact.", "ar": "آراء ناس منشورة، مش حقيقة متأكد منها."}


def _topic_stats(rows: list[tuple[str, int | None, dict]]) -> dict[str, dict]:
    """rows: (text, rating, evidence). Evidence keeps praise and complaints apart."""
    stats: dict[str, dict] = {}
    for text, rating, evidence in rows:
        for key, sign in classify(text, rating).items():
            s = stats.setdefault(key, {"positive": 0, "negative": 0, "praise": [], "complaints": []})
            s["positive" if sign > 0 else "negative"] += 1
            s["praise" if sign > 0 else "complaints"].append(evidence)
    for s in stats.values():
        s["mentions"] = s["positive"] + s["negative"]
        s["positive_share"] = round(s["positive"] / s["mentions"], 2)
    return stats


def _known(stats: dict, enough: bool, key: str) -> dict | None:
    s = stats.get(key)
    return s if enough and s and s["mentions"] >= MIN_TOPIC_MENTIONS else None


def _public(s: dict | None) -> dict:
    if s is None:
        return {"status": "not_enough_data"}
    return {"status": "ok", "positive": s["positive"], "negative": s["negative"], "mentions": s["mentions"],
            "positive_share": s["positive_share"]}


def _point(key: str, s: dict, side: str) -> dict:
    return {"topic": key, "label_ar": TOPICS[key][0], "label_en": TOPICS[key][1], **_public(s),
            "evidence": s[side][:MAX_EVIDENCE]}


def compare(db: Session, tenant_id: str) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)
    own_rows = (db.query(Feedback.id, Feedback.text, Feedback.rating)
                .filter(Feedback.tenant_id == tenant_id, Feedback.quality_status == "validated",
                        Feedback.occurred_at >= since)
                .order_by(Feedback.occurred_at.desc()).limit(5000).all())
    own = _topic_stats([(r.text, r.rating, {"feedback_id": r.id}) for r in own_rows])
    own_enough = len(own_rows) >= MIN_OPINIONS

    competitors, sides = [], []
    for c in (db.query(Competitor).filter_by(tenant_id=tenant_id, status="confirmed")
              .order_by(Competitor.created_at, Competitor.name).all()):
        items = (db.query(CompetitorItem)
                 .filter(CompetitorItem.tenant_id == tenant_id, CompetitorItem.competitor_id == c.id,
                         or_(CompetitorItem.occurred_at.is_(None), CompetitorItem.occurred_at >= since))
                 .order_by(CompetitorItem.collected_at.desc(), CompetitorItem.id).all())
        opinions = [i for i in items if i.kind == "opinion"]
        stats = _topic_stats([(i.text, i.rating, {"item_id": i.id, "url": i.source_url, "source": i.source})
                              for i in opinions])
        enough = len(opinions) >= MIN_OPINIONS
        known = {k: s for k in TOPICS if (s := _known(stats, enough, k))}
        order = sorted(known, key=lambda k: -known[k]["mentions"])
        sides.append((c, known))
        competitors.append({
            "id": c.id, "name": c.name, "area": c.area, "opinions": len(opinions),
            "status": "ok" if enough else "not_enough_data", "minimum_opinions": MIN_OPINIONS,
            "sources": sorted({i.source for i in items}),
            "strengths": [_point(k, known[k], "praise") for k in order if known[k]["positive_share"] >= STRONG],
            "weaknesses": [_point(k, known[k], "complaints") for k in order if known[k]["positive_share"] <= WEAK],
            "features": [{"text": i.text[:200], "topics": sorted(topics_in(i.text)), "url": i.source_url,
                          "source": i.source, "item_id": i.id} for i in items if i.kind == "feature"][:20],
        })

    topics, owner_better, competitor_better, gaps = [], [], [], []
    for key, (label_ar, label_en, *_rest) in TOPICS.items():
        mine = _known(own, own_enough, key)
        rows = []
        for c, known in sides:
            theirs = known.get(key)
            if mine is None or theirs is None:
                verdict = "not_enough_data"
            else:
                diff = round(mine["positive_share"] - theirs["positive_share"], 2)
                verdict = ("owner_better" if diff >= BETTER_BY
                           else "competitor_better" if diff <= -BETTER_BY else "similar")
                found = {"topic": key, "competitor_id": c.id, "competitor": c.name, "difference": abs(diff)}
                if verdict == "owner_better":
                    owner_better.append(found)
                elif verdict == "competitor_better":
                    competitor_better.append(found)
            rows.append({"id": c.id, "name": c.name, "verdict": verdict, **{"opinion": _public(theirs)}})
        measured = [s for s in [mine, *(known.get(key) for _, known in sides)] if s]
        if len(measured) >= 2 and all(s["positive_share"] <= WEAK for s in measured):
            gaps.append({"topic": key, "businesses_measured": len(measured)})
        if measured:
            topics.append({"topic": key, "label_ar": label_ar, "label_en": label_en, "owner": _public(mine),
                           "owner_complaint_ids": [e["feedback_id"] for e in (mine or {}).get("complaints", [])][:100],
                           "competitors": rows})
    comparable = any(r["verdict"] != "not_enough_data" for t in topics for r in t["competitors"])
    status = "no_confirmed_competitors" if not sides else "ok" if comparable or gaps else "not_enough_data"
    return {
        "status": status, "label": LABEL, "claim_type": "public_opinion", "window_days": WINDOW_DAYS,
        "minimums": {"opinions_per_business": MIN_OPINIONS, "mentions_per_topic": MIN_TOPIC_MENTIONS},
        "owner": {"opinions": len(own_rows), "status": "ok" if own_enough else "not_enough_data"},
        "competitors": competitors, "topics": topics,
        "owner_better": sorted(owner_better, key=lambda x: -x["difference"]),
        "competitor_better": sorted(competitor_better, key=lambda x: -x["difference"]), "gaps": gaps,
    }
