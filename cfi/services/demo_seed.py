"""Synthetic demo: one cafe, two branches, and the whole loop, for filming and local tries.

Feedback -> Intelligence -> Action -> Improvement -> back to the customer, run through the same services the
API uses (collection, quality, analysis, approval, task split, done/verify, measurement, customer thread).

Everything here is synthetic. No real people, reviews, phone numbers or businesses. Every feedback row has an
external ID starting with SYNTHETIC-DEMO- and `synthetic_demo: true` in its raw payload, and the tenant name
says "demo". The "Google reviews" rows are a hand-written sample, not collected from Google.

Time is shifted on purpose so the before/after window has data on both sides: the completed tasks are dated
7 days ago, feedback before them 8-13 days ago and feedback after them 0-6 days ago.
"""
from __future__ import annotations

import hashlib
import random
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from cfi.db.models import APIKey, AnalysisRun, BusinessBranch, Feedback, Issue, QRTarget, Tenant
from cfi.services import action_approval, action_measurement, action_tasks, branding, competitor_collection
from cfi.services import competitors, customer_portal
from cfi.services import customer_thread
from cfi.services.analysis import analyze_validated_feedback
from cfi.services.audit import record_audit_event
from cfi.services.collection import collect_feedback_batch
from cfi.services.quality import validate_pending_feedback
from cfi.services.tenant_settings import set_language

TENANT_ID = "demo-cafe"
TENANT_NAME = "مقهى حبة النيل · Nile Bean Café (demo)"
ACTOR = "demo-seed"
BRANCHES = {
    "zamalek": ("فرع الزمالك · Zamalek", "شارع وهمي 12، الزمالك (عنوان تجريبي)"),
    "maadi": ("فرع المعادي · Maadi", "شارع وهمي 9، المعادي (عنوان تجريبي)"),
}
ROLE_KEYS = (  # (label, CFI role). The branch manager is an admin; staff use an analyst key.
    ("owner", "owner"),
    ("branch_manager", "admin"),
    ("staff", "analyst"),
)

# The complaint behind action 1 (slow service at peak hours), in Arabic and English, across sources.
SLOW_BEFORE = [
    ("qr", 2, "استنيت 25 دقيقة على اللاتيه والمكان مش زحمة أوي"),
    ("qr", 2, "الطلب اتأخر جداً وقت الضهر، والكاشير كان لوحده"),
    ("google_reviews_sample", 3, "Great coffee but the queue at 2pm was 20 minutes long."),
    ("whatsapp", 2, "يا جماعة الطلب بياخد وقت كبير الصبح قبل الشغل، اتأخرت على الاجتماع"),
    ("qr", 3, "القهوة حلوة بس الانتظار طويل"),
    ("google_reviews_sample", 2, "Waited forever for a cappuccino. Staff seemed overwhelmed at lunch."),
    ("qr", 1, "طلبت ومحدش سألني تاني، استنيت نص ساعة ومشيت"),
    ("whatsapp", 3, "Service was slow during rush hour, otherwise nice place."),
    ("qr", 2, "الطابور طويل ومفيش حد بينظمه"),
    ("google_reviews_sample", 3, "Lovely place, slow service at peak times."),
    ("qr", 2, "التأخير في التحضير بقى عادة كل يوم"),
    ("qr", 3, "الباريستا شاطر بس لوحده والضغط عليه كبير"),
    ("whatsapp", 2, "اتأخر الأوردر 20 دقيقة، ياريت تزودوا حد وقت الزحمة"),
    ("google_reviews_sample", 2, "Order took 25 minutes on a weekday morning."),
]
FAST_AFTER = [
    ("qr", 5, "المرة دي الطلب جه في 5 دقايق، فرق كبير!"),
    ("qr", 4, "الخدمة بقت أسرع بكتير وقت الضهر"),
    ("google_reviews_sample", 5, "Much faster service now, a second barista at lunch makes a difference."),
    ("whatsapp", 4, "شكراً، الطلب كان سريع النهاردة الصبح"),
    ("qr", 5, "سرعة ممتازة والقهوة زي ما هي حلوة"),
    ("google_reviews_sample", 4, "Quick service and friendly staff."),
    ("qr", 4, "الطابور بيمشي بسرعة دلوقتي"),
    ("whatsapp", 5, "Got my flat white in minutes, thank you!"),
    ("qr", 4, "التحسن واضح في وقت الانتظار"),
    ("qr", 5, "خدمة سريعة ومنظمة"),
    ("google_reviews_sample", 4, "Service has really improved lately."),
    ("qr", 4, "استنيت أقل من 7 دقايق وقت الزحمة"),
    ("whatsapp", 4, "الأوردر جه بسرعة، برافو"),
    ("qr", 5, "أحسن من الأول بكتير"),
]
# Action 2 (Maadi seating area is hot in the afternoon): approved and split, tasks still open for the live demo.
HOT_SEATING = [
    ("qr", 2, "التكييف في الدور التاني ضعيف والمكان حر بعد العصر"),
    ("google_reviews_sample", 3, "Upstairs seating gets very warm in the afternoon."),
    ("qr", 2, "مقدرتش أقعد أشتغل من الحر"),
    ("whatsapp", 3, "ياريت تشوفوا التكييف فوق"),
]
# Action 3 (Wi-Fi drops): only proposed, so the owner approves it on camera.
WIFI = [
    ("qr", 3, "الواي فاي بيفصل كتير"),
    ("google_reviews_sample", 3, "Wi-Fi keeps dropping, hard to work here."),
    ("qr", 2, "النت ضعيف جداً ومفيش فيشة جنب الترابيزات"),
]
PRAISE = [
    ("qr", 5, "أحسن سبانش لاتيه في المنطقة"),
    ("google_reviews_sample", 5, "Best V60 in Cairo, beautiful branch."),
    ("qr", 4, "المكان هادي ولطيف"),
]
# Fictional competitors. The names are invented and say "demo"; links use the reserved example.com domain.
RIVAL_FAST = "محمصة الهدهد الخيالية · Imaginary Hoopoe Roasters (demo)"
RIVAL_COZY = "كافيه السحابة الوهمية · Make-Believe Cloud Café (demo)"
RIVAL_SUGGESTED = "قهوة الفانوس الخيالي · Fictional Lantern Coffee (demo)"
RIVAL_OPINIONS = {
    RIVAL_FAST: [
        (5, "الخدمة سريعة جداً حتى وقت الزحمة"), (5, "Fast service, in and out in five minutes."),
        (4, "سريع والطلب مظبوط"), (5, "Quick pickup line."), (5, "الواي فاي ممتاز للشغل"),
        (4, "Great wifi and plenty of sockets."), (5, "النت سريع والواي فاي كويس"), (2, "القهوة محروقة"),
        (2, "Coffee tasted burnt."), (3, "القهوة وحشة بس الخدمة سريعة"), (2, "الركن مشكلة كل مرة"),
        (2, "Parking is terrible here."), (2, "مفيش ركن خالص وده وحش"),
    ],
    RIVAL_COZY: [
        (5, "المكان هادي ومريح"), (5, "Cozy place, very quiet."), (4, "القعدة مريحة جداً"), (5, "Comfortable seating."),
        (2, "الخدمة بطيئة"), (2, "Slow service, waited 30 minutes."), (1, "الطلب اتأخر جداً"),
        (2, "الأسعار غالية"), (2, "Overpriced for the size."), (2, "غالي على الفاضي"),
        (2, "الركن وحش"), (1, "Parking was awful."), (2, "الركن مشكلة كبيرة"),
    ],
}
RIVAL_OFFERS = {RIVAL_FAST: "خصم 10% للطلاب · 10% student discount", RIVAL_COZY: "قعدة شغل هادية بحجز · Bookable quiet work corner"}
LIVE_COMPLAINT = "طلبت كابتشينو واستنيت 30 دقيقة، ومحدش اعتذر"  # the customer who gets «اتصلّحت»


@dataclass
class DemoResult:
    tenant_id: str
    keys: dict[str, str]
    branches: list[str]
    qr_tokens: dict[str, str]
    follow_case_id: str
    follow_receipt: str
    issues: dict[str, str]
    measurement: dict[str, dict]
    feedback_count: int
    logo_png: bytes = field(repr=False, default=b"")


class DemoExists(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def logo_svg() -> bytes:
    """A synthetic logo: coffee bean on a teal disc with the demo name. Not any real brand."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 160" width="400" height="160">'
        '<circle cx="80" cy="80" r="64" fill="#0f5e5a"/>'
        '<ellipse cx="80" cy="80" rx="30" ry="42" fill="#c8a27a" transform="rotate(25 80 80)"/>'
        '<path d="M68 46 Q92 80 70 114" stroke="#0f5e5a" stroke-width="6" fill="none"/>'
        '<text x="160" y="72" font-family="Tahoma, Arial, sans-serif" font-size="34" font-weight="bold" '
        'fill="#3b2a1e" direction="rtl">حبة النيل</text>'
        '<text x="160" y="116" font-family="Arial, sans-serif" font-size="28" fill="#0f5e5a">Nile Bean Café</text>'
        "</svg>"
    ).encode()


def logo_png() -> bytes:
    """Raster version for the printed poster (PIL cannot shape Arabic, so the raster carries the Latin name)."""
    image = Image.new("RGBA", (800, 320), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((32, 32, 288, 288), fill=(15, 94, 90, 255))
    bean = Image.new("RGBA", (130, 180), (0, 0, 0, 0))
    ImageDraw.Draw(bean).ellipse((0, 0, 129, 179), fill=(200, 162, 122, 255))
    ImageDraw.Draw(bean).arc((20, 0, 110, 180), 250, 110, fill=(15, 94, 90, 255), width=10)
    bean = bean.rotate(-25, expand=True)
    image.paste(bean, (160 - bean.width // 2, 160 - bean.height // 2), bean)
    try:
        from PIL import ImageFont
        big = ImageFont.load_default(size=64)
        small = ImageFont.load_default(size=40)
    except (TypeError, OSError):  # very old Pillow
        big = small = None
    draw.text((320, 100), "Nile Bean", fill=(59, 42, 30, 255), font=big)
    draw.text((324, 190), "CAFE · demo", fill=(15, 94, 90, 255), font=small)
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _key(db: Session, tenant_id: str, label: str, role: str) -> str:
    raw = "cfi_demo_" + secrets.token_urlsafe(24)
    db.add(APIKey(id=str(uuid4()), tenant_id=tenant_id, name=f"Demo {label}", key_prefix=raw[:12],
                  key_hash=hashlib.sha256(raw.encode()).hexdigest(), role=role))
    record_audit_event(db, tenant_id, "api_key.created", "api_key", raw[:12],
                       {"name": f"Demo {label}", "role": role, "actor": ACTOR})
    return raw


def _rows(pool, branch: str, days: tuple[float, float], rng: random.Random, tag: str) -> list[dict]:
    rows = []
    for i, (source, rating, text) in enumerate(pool):
        when = _now() - timedelta(days=rng.uniform(*days), minutes=rng.randint(0, 600))
        rows.append({"source": source, "rating": rating, "text": text, "branch_id": branch,
                     "occurred_at": when.isoformat(), "external_id": f"SYNTHETIC-DEMO-{tag}-{branch}-{i}",
                     "synthetic_demo": True})
    return rows


def _collect(db: Session, tenant_id: str, rows: list[dict]) -> None:
    by_source: dict[str, list[dict]] = {}
    for row in rows:
        source = row.pop("source")
        by_source.setdefault(source, []).append(row)
    for source, records in by_source.items():
        collect_feedback_batch(db, tenant_id, source, records, permissions_verified=True)


def _ids(db: Session, tenant_id: str, prefix: str) -> list[str]:
    return [r.id for r in db.query(Feedback.id).filter(
        Feedback.tenant_id == tenant_id, Feedback.external_id.like(f"{prefix}%")).all()]


def _issue(db: Session, tenant_id: str, title: str, description: str, evidence: list[str], priority: str,
           baseline: float | None = None, target: float | None = None, created: datetime | None = None) -> Issue:
    measured = baseline is not None
    issue = Issue(id=str(uuid4()), tenant_id=tenant_id, title=title, description=description, priority=priority,
                  owner="Rafiq", evidence_ids=evidence[:100],
                  metric_name="avg_rating" if measured else None,
                  metric_direction="increase" if measured else None,
                  baseline_value=baseline, target_value=target, created_at=created or _now())
    db.add(issue)
    record_audit_event(db, tenant_id, "issue.created", "issue", issue.id, {"priority": priority, "actor": ACTOR})
    db.flush()
    return issue


def _avg(db: Session, ids: list[str]) -> float:
    ratings = [r.rating for r in db.query(Feedback.rating).filter(Feedback.id.in_(ids)).all() if r.rating]
    return round(sum(ratings) / len(ratings), 2)


def _seed_competitors(db: Session, tenant_id: str) -> None:
    """Two confirmed fictional competitors with synthetic opinions, and one suggestion left for the owner to decide."""
    def research(name: str, reason: str, n: int) -> dict:
        return {"name": name, "area": "الزمالك · Zamalek", "business_type": "cafe", "price_level": "mid", "reason": reason,
                "evidence_links": [f"https://example.com/demo/guide-{n}"]}

    found = competitors.suggest(db, tenant_id, [
        research(RIVAL_FAST, "نفس المنطقة ونفس مستوى السعر (مثال) · Same area and price level (example)", 1),
        research(RIVAL_COZY, "نفس الزباين: شغل ومذاكرة (مثال) · Same crowd: work and study (example)", 2),
        research(RIVAL_SUGGESTED, "فاتح جديد قريب من فرع المعادي (مثال) · New, near the Maadi branch (example)", 3),
    ])["stored"]
    for i, row in enumerate(found[:2], start=1):
        competitors.decide(db, row, "owner", keys_label("owner"), confirm=True)
        opinions = [{"rating": rating, "text": text, "url": f"https://example.com/demo/{i}/{n}"}
                    for n, (rating, text) in enumerate(RIVAL_OPINIONS[row.name])]
        offer = {"kind": "feature", "text": RIVAL_OFFERS[row.name], "url": f"https://example.com/demo/{i}/offers"}
        competitor_collection.ingest(db, row, [*opinions, offer], "synthetic_demo")


def seed(db: Session, tenant_id: str = TENANT_ID, rng_seed: int = 7) -> DemoResult:
    """Create the demo tenant and run the loop. Refuses to touch an existing tenant with the same id."""
    if db.get(Tenant, tenant_id) is not None:
        raise DemoExists(tenant_id)
    rng = random.Random(rng_seed)
    db.add(Tenant(id=tenant_id, name=TENANT_NAME, business_type="cafe", country="EG"))
    db.flush()
    set_language(db, tenant_id, "ar")
    for branch_id, (name, address) in BRANCHES.items():
        db.add(BusinessBranch(id=branch_id, tenant_id=tenant_id, name=name, address=address))
    keys = {label: _key(db, tenant_id, label, role) for label, role in ROLE_KEYS}

    # Owner logo and one QR per branch (the posters are rendered from these by the runner).
    raster = logo_png()
    branding.store_logo(db, tenant_id, "nile-bean.svg", "image/svg+xml", logo_svg(), raster, ACTOR)
    qr_tokens: dict[str, str] = {}
    targets: dict[str, QRTarget] = {}
    for branch_id, (name, _) in BRANCHES.items():
        target = QRTarget(id=str(uuid4()), token=uuid4().hex + uuid4().hex, tenant_id=tenant_id,
                          label=f"QR · {name}", branch_id=branch_id)
        db.add(target)
        targets[branch_id] = target
        qr_tokens[branch_id] = target.token
    db.flush()

    # 1. Feedback arrives from QR, a Google reviews sample and WhatsApp, in Arabic and English.
    rows: list[dict] = []
    for branch_id in BRANCHES:
        rows += _rows(SLOW_BEFORE, branch_id, (8, 13), rng, "slow-before")
        rows += _rows(FAST_AFTER, branch_id, (0.2, 6.5), rng, "fast-after")
        rows += _rows(PRAISE, branch_id, (1, 20), rng, "praise")
    rows += _rows(HOT_SEATING, "maadi", (1, 6), rng, "hot")
    rows += _rows(WIFI, "maadi", (0.5, 4), rng, "wifi") + _rows(WIFI[:2], "zamalek", (0.5, 4), rng, "wifi")
    _collect(db, tenant_id, rows)

    # The one complaint a customer will follow in the PWA: sent from the Zamalek QR 10 days ago.
    when = _now() - timedelta(days=10)
    collect_feedback_batch(db, tenant_id, "qr", [{
        "rating": 1, "text": LIVE_COMPLAINT, "branch_id": "zamalek", "qr_target_id": targets["zamalek"].id,
        "occurred_at": when.isoformat(), "external_id": "SYNTHETIC-DEMO-follow-zamalek", "synthetic_demo": True,
    }], permissions_verified=True)
    follow_feedback = db.query(Feedback).filter_by(tenant_id=tenant_id,
                                                   external_id="SYNTHETIC-DEMO-follow-zamalek").one()
    case, receipt = customer_portal.open_case(db, targets["zamalek"], follow_feedback.id, None)
    case.created_at = case.status_updated_at = when
    customer_thread.staff_reply(db, case, "آسفين جداً على التأخير. رفيق سجّل الشكوى وبنشتغل على حل وقت الزحمة.",
                                "owner", ACTOR, send_whatsapp=False)

    # 2. Quality gate, then the baseline analysis produces insights with evidence.
    validate_pending_feedback(db, tenant_id)
    result = analyze_validated_feedback(db, tenant_id)
    db.add(AnalysisRun(id=str(uuid4()), tenant_id=tenant_id, status="completed", provider="deterministic",
                       model="baseline-v1", records_covered=result["records_covered"], result=result))

    # 3. Rafiq proposes the action; the owner approves it.
    slow_ids = _ids(db, tenant_id, "SYNTHETIC-DEMO-slow-before-") + [follow_feedback.id]
    baseline = _avg(db, slow_ids)
    issue = _issue(db, tenant_id,
                   "تقليل وقت الانتظار وقت الزحمة · Cut peak-hour waiting time",
                   "Rafiq: 29 complaints in two weeks say orders take 20-30 minutes at lunch and before work, "
                   "in both branches. Suggested: a second barista 12-3pm and a pickup-order queue screen.",
                   slow_ids, "high", baseline=baseline, target=4.0, created=_now() - timedelta(days=8, hours=6))
    action_approval.decide_issue(db, issue, "owner", keys_label("owner"), approve=True)
    issue.approved_at = _now() - timedelta(days=8)
    record_audit_event(db, tenant_id, "issue.approval_decided", "issue", issue.id, {"approval_status": "approved"})

    # 4. Split into branch and role tasks; staff mark them done; the manager verifies.
    tasks = action_tasks.split_action(db, issue, list(BRANCHES), ["branch_manager", "staff"], ACTOR)
    record_audit_event(db, tenant_id, "action.split", "issue", issue.id, {"tasks": len(tasks)})
    notes = {"branch_manager": "جدول الشيفت اتعدل: باريستا تاني من 12 لـ 3",
             "staff": "شاشة طلبات الاستلام شغالة والطابور منظم"}
    done_at = _now() - timedelta(days=7)
    for task in tasks:
        action_tasks.mark_done(db, task, "analyst", "demo-staff", notes[task.assigned_role])
        action_tasks.verify(db, task, "admin", "demo-branch-manager")
        task.done_at, task.verified_at = done_at, done_at + timedelta(hours=3)
    db.flush()

    # 5. Before/after per branch, from validated feedback only.
    measurement = {b: action_measurement.measure_branch(db, tenant_id, issue.id, b) for b in BRANCHES}
    after_ids = _ids(db, tenant_id, "SYNTHETIC-DEMO-fast-after-")
    issue.outcome_value = _avg(db, after_ids)
    issue.outcome_note = "Raw branch ratings rose. Each channel needs more ratings before comparing like with like."
    issue.outcome_recorded_at = _now()

    # 6. Resolve the improvement: the customer behind the complaint gets «اتصلّحت» in the app.
    issue.status = "resolved"
    customer_thread.notify_fixed(db, issue, ACTOR)

    # Action 2: approved and split; tasks are open for the staff PWA on camera.
    hot = _issue(db, tenant_id, "تحسين التكييف في الدور التاني · Cool the upstairs seating (Maadi)",
                 "Rafiq: afternoon guests in Maadi say the upstairs area is too hot to stay.",
                 _ids(db, tenant_id, "SYNTHETIC-DEMO-hot-"), "medium", created=_now() - timedelta(days=1))
    action_approval.decide_issue(db, hot, "owner", keys_label("owner"), approve=True)
    action_tasks.split_action(db, hot, ["maadi"], ["branch_manager", "staff"], ACTOR)

    # Action 3: proposed only; the owner approves it live.
    wifi = _issue(db, tenant_id, "تقوية الواي فاي وإضافة فيش · Fix Wi-Fi and add sockets",
                  "Rafiq: remote workers in both branches report Wi-Fi drops and no sockets near tables.",
                  _ids(db, tenant_id, "SYNTHETIC-DEMO-wifi-"), "medium", created=_now() - timedelta(hours=5))
    _seed_competitors(db, tenant_id)
    db.commit()

    return DemoResult(
        tenant_id=tenant_id, keys=keys, branches=list(BRANCHES), qr_tokens=qr_tokens,
        follow_case_id=case.id, follow_receipt=receipt,
        issues={"completed": issue.id, "open_tasks": hot.id, "proposed": wifi.id},
        measurement=measurement, feedback_count=db.query(Feedback).filter_by(tenant_id=tenant_id).count(),
        logo_png=raster,
    )


def keys_label(label: str) -> str:
    return f"demo-{label}"
