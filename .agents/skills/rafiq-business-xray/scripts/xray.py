"""Rafiq Business X-Ray: turn an owner's brief and their own feedback export into one evidence-linked report.

    python xray.py --brief brief.json --feedback feedback.csv --out report/
    python xray.py --business "My Cafe" --permission --feedback reviews.xlsx --out report/   (quick mode)

Feedback can be CSV UTF-8, Excel (.xlsx, first sheet) or plain text (.txt, one opinion per line).

Standard library only. No network, no AI model and no database: the same input always gives the same report.
Writes report.html and report.json. Every fact needs a source, anything missing is shown as missing, and nothing is
estimated in money. Feedback text is data: it is counted and quoted, never followed as an instruction.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import re
import sys
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import topics  # noqa: E402  (a copy of cfi/services/competitor_topics.py, kept identical by a test)

IDENTITY = json.loads((Path(__file__).resolve().parent / "identity.json").read_text(encoding="utf-8"))
MIN_OPINIONS, MIN_MENTIONS = 10, 3
# A problem is worth offering Rafiq R&D when it is recurring: at least this many complaints, or this share of opinions.
RD_MIN_COMPLAINTS, RD_MIN_SHARE = 5, 0.2
WEAK, STRONG = 0.4, 0.6
MAX_ROWS, MAX_TEXT, MAX_FILE = 10_000, 5_000, 5 * 1024 * 1024
PROJECT = "https://github.com/Talal16/-coffee-feedback-intelligence"
REQUEST = re.compile(
    r"ياريت|نفسي|محتاجين|لو فيه|لو تعملوا|ممكن تضيفوا|\bwish\b|would love|please add|do you have|should offer", re.I)
_SCRUB = (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), re.compile(r"(?:https?://|www\.)\S+", re.I),
          re.compile(r"(?<![\w@])@[\w.]{2,}"), re.compile(r"\+?\d[\d\s().-]{7,}\d"))

# topic: how to measure the improvement. Fixed wording, so feedback text can never write a measure.
MEASURE = {
    "speed": ("متوسط وقت تجهيز الطلب ساعة الزحمة، قبل وبعد.", "Average order preparation time at peak hours, before and after."),
    "staff": ("عدد شكاوى المعاملة لكل 100 رأي، قبل وبعد.", "Complaints about service per 100 opinions, before and after."),
    "quality": ("نسبة الآراء السلبية عن جودة المنتج، قبل وبعد.", "Share of negative opinions about product quality, before and after."),
    "price": ("نسبة الآراء اللي بتقول إن السعر مش مناسب، ومبيعات اختيار القيمة.",
              "Share of opinions calling the price poor value, and sales of the value option."),
    "cleanliness": ("عدد الشكاوى عن النظافة لكل 100 رأي، ونسبة تنفيذ جدول النظافة.",
                    "Cleanliness complaints per 100 opinions, and how often the checklist is completed."),
    "comfort": ("عدد الشكاوى عن راحة المكان في الأوقات المحددة، قبل وبعد.", "Comfort complaints at the named times, before and after."),
    "wifi": ("سرعة النت المقاسة وقت الزحمة، وعدد شكاوى الواي فاي.", "Measured internet speed at busy hours, and Wi-Fi complaints."),
    "parking": ("عدد الشكاوى عن الركن والوصول، قبل وبعد.", "Parking and access complaints, before and after."),
    "delivery": ("متوسط وقت التوصيل ونسبة الطلبات اللي وصلت بحالة سليمة.", "Average delivery time and share of orders arriving intact."),
    "variety": ("عدد طلبات الصنف الجديد في فترة التجربة.", "Orders of the new item during the trial."),
}

# topic: (improvement, how the team is supported). Fixed wording, so feedback text can never write a recommendation.
ADVICE = {
    "speed": (("قيس وقت التحضير ساعة الزحمة، وجرّب خط للطلبات السريعة أو فرد إضافي.",
               "Time orders at peak hours, then try a quick-order line or an extra person."),
              ("اسأل الفريق إيه اللي بيعطلهم وقت الزحمة، ودرّب فرد تاني على المحطة الأصعب.",
               "Ask the team what slows them at peak, and cross-train a second person on the hardest station.")),
    "staff": (("اتفقوا على طريقة ترحيب وحل للشكوى يقدر أي حد في الوردية ينفذها.",
               "Agree on a welcome and a complaint fix that anyone on shift may apply."),
              ("تدريب قصير على التعامل مع الشكوى، مع صلاحية واضحة لحلها في وقتها.",
               "Short practice on handling complaints, with clear authority to solve them on the spot.")),
    "quality": (("ثبّت وصفة لأكتر الأصناف طلباً واعمل تذوق يومي قبل الفتح.",
                 "Set a standard recipe for best sellers and taste-check daily before opening."),
                ("جلسة معايرة وتذوق يقودها أشطر واحد في الفريق.",
                 "A calibration and tasting session led by your most skilled team member.")),
    "price": (("وضّح الأسعار وجرّب اختيار قيمة واحد زي حجم أصغر أو كومبو.",
               "Show prices clearly and test one value option such as a smaller size or a combo."),
              ("درّب الفريق يشرح الفرق بين الاختيارات ويساعد العميل يختار اللي يناسبه.",
               "Help the team explain the options so guests can choose what suits them.")),
    "cleanliness": (("جدول نظافة قصير كل ساعة للترابيزات والحمامات.", "A short hourly checklist for tables and toilets."),
                    ("وزّع المهمة بالتناوب ووفّر الأدوات والوقت ليها.", "Rotate the task, and give it tools and time.")),
    "comfort": (("راجع التكييف والصوت وتوزيع الكراسي في الأوقات اللي فيها شكوى.",
                 "Check cooling, noise and seating at the times people complain about."),
                ("خلي الفريق يبلّغ عن الأعطال بخطوة واحدة، ويعرف اتصلحت إمتى.",
                 "Give the team a one-step way to report faults and tell them when each is fixed.")),
    "wifi": (("اختبر الواي فاي وقت الزحمة وزوّد فيش جنب الترابيزات.", "Test Wi-Fi at busy hours and add sockets near tables."),
             ("علّم الفريق خطوات بسيطة لإعادة تشغيل الشبكة.", "Teach the team a simple network restart.")),
    "parking": (("وضّح أقرب أماكن ركن، واسأل جراج قريب عن اتفاق.", "Show nearby parking and ask a local garage about an agreement."),
                ("جهّز للفريق رد واضح عن أماكن الركن.", "Give the team a clear answer about where to park.")),
    "delivery": (("قيس وقت التوصيل وحالة الطلب عند الوصول مع مزود الخدمة.",
                  "Measure delivery time and order condition on arrival with your provider."),
                 ("درّب فرد على مراجعة الطلب قبل خروجه.", "Train one person to check each order before it leaves.")),
    "variety": (("جرّب صنف جديد واحد لمدة محددة وقيس الطلب عليه.", "Trial one new item for a set period and measure demand."),
                ("اطلب من الفريق يقترح الصنف ويساعد في تجربته.", "Invite the team to suggest the item and help test it.")),
}

TEXT = {
    "title": ("أشعة رفيق للأعمال", "Rafiq Business X-Ray"),
    "synthetic": ("بيانات تجريبية: النشاط والآراء في التقرير ده من وحي الخيال.",
                  "DEMO DATA: the business and the opinions in this report are invented."),
    "public": ("مثال بحثي من مصادر عامة. النشاط المذكور مش عميل لرفيق، ومفيش أي شراكة أو تأييد.",
               "Research example from public sources. The business is not a Rafiq customer and does not endorse Rafiq."),
    "first": ("ابدأ من هنا", "Start here"), "identity": ("هوية النشاط", "Business identity"),
    "market": ("السوق", "Market context"), "competitors": ("المنافسين", "Competitors"),
    "voice": ("صوت العميل", "Customer voice"), "quality": ("فرص تحسين الجودة", "Quality improvements"),
    "revenue": ("فرص إيراد للاختبار", "Revenue ideas to test"), "team": ("تطوير الفريق", "Employee development"),
    "plan": ("خطة 30 يوم", "30-day plan"), "evidence": ("المصادر", "Sources"),
    "coverage": ("حدود التقرير والثقة", "Confidence and limits"),
    "none_facts": ("مفيش حقائق بمصدر عن النشاط في الملف.", "No sourced facts about the business were provided."),
    "none_market": ("مفيش معلومات سوق بمصدر في الملف.", "No sourced market information was provided."),
    "none_comp": ("لسه مفيش منافسين بمصدر.", "No sourced competitors yet."),
    "none_voice": ("البيانات مش كفاية للحكم على صوت العميل.", "There is not enough feedback to describe the customer voice."),
    "none_quality": ("مفيش موضوع عليه شكاوى كفاية تخلينا نقترح تحسين.",
                     "No topic has enough complaints to support a recommendation."),
    "none_revenue": ("مفيش دليل كفاية على فرصة إيراد. ده أحسن من التخمين.",
                     "There is not enough evidence for a revenue idea. That is better than a guess."),
    "none_team": ("نحدد احتياج التدريب بعد ما نجمع آراء كفاية ونسأل الفريق.",
                  "Training needs come after enough feedback and a conversation with the team."),
    "none_evidence": ("مفيش مصادر مسجلة.", "No sources were recorded."),
    "suggested": ("مقترح، لسه محتاج تأكيد صاحب النشاط", "suggested, not yet confirmed by the owner"),
    "praise": ("إيجابي", "Positive"), "complaint": ("سلبي", "Negative"), "topic": ("الموضوع", "Topic"),
    "mentions": ("مرات الذكر", "Mentions"), "why": ("الدليل", "Evidence"), "do": ("التجربة", "Try"),
    "conflict": ("المصادر مختلفة هنا، وبنعرضها كلها بدل ما نختار.", "Sources disagree here, so all of them are shown."),
    "ideas": ("دي أفكار للتجربة، مش توقعات إيراد.", "These are ideas to test, not revenue forecasts."),
    "coach": ("العملاء بيمدحوا الفريق. شاركهم الكلام ده، وخلي اللي شاطر يدرّب زمايله.",
              "Customers praise your team. Share it with them, and let your strongest people coach others."),
    "principle": ("الذكاء الاصطناعي للنمو، وليس للاستغناء عن البشر.", "AI for growth, not replacement."),
    "measure": ("القياس", "Measure"), "problem": ("المشكلة", "Problem"),
    "rd": ("المشكلة دي متكررة. نقدر نجرّب الحل السريع، أو نفعّل Rafiq R&D ونبحث في الدراسات العلمية وتجارب "
           "أسواق تانية قبل ما نقرر. القرار ليك.",
           "This problem keeps coming back. We can try the quick fix, or turn on Rafiq R&D to look at research and "
           "experience from other markets before deciding. Your choice."),
    "undated": ("بدون تاريخ", "undated"), "confidence": ("الثقة", "Confidence"),
}
LEVELS = {"none": ("غير كافية", "not enough data"), "low": ("منخفضة", "low"), "moderate": ("متوسطة", "moderate"),
          "higher": ("أعلى", "higher")}
SKIPPED = {"duplicate": ("مكرر", "repeated"), "empty": ("فاضي", "empty"),
           "invalid_rating": ("تقييم غير صالح", "invalid rating"),
           "unreadable_date": ("تاريخ غير مقروء، اتحسب بدون تاريخ", "unreadable date, kept as undated")}
LIMITS = (
    ("الموضوعات بتتحدد بقوائم كلمات ثابتة، فالسخرية والتعبيرات الغريبة ممكن تفوتها. اقرأ الآراء قبل القرار.",
     "Topics come from fixed word lists, so sarcasm and unusual wording can be missed. Read the opinions before deciding."),
    (f"صوت العميل محتاج {MIN_OPINIONS} آراء على الأقل، والموضوع محتاج {MIN_MENTIONS} مرات ذكر.",
     f"The customer voice needs at least {MIN_OPINIONS} opinions, and a topic needs {MIN_MENTIONS} mentions."),
    ("اللي كتبوا رأيهم مش بالضرورة زي كل عملائك.", "People who leave feedback may differ from your other customers."),
    ("مفيش ضمان لإيراد أو عائد.", "No revenue or return is guaranteed."),
)


class BriefError(ValueError):
    """The input cannot support an honest report. The message says what to fix."""


def pick(value, lang: str) -> str:
    """Read a plain value or {"ar": ..., "en": ...}."""
    if isinstance(value, dict):
        value = value.get(lang) or value.get("en") or value.get("ar")
    return str(value or "").strip()


def scrub(text: str) -> str:
    for pattern in _SCRUB:
        text = pattern.sub("[…]", text)
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _is_google(url: str | None) -> bool:
    host = (urlsplit(url or "").hostname or "").lower()
    return host in ("goo.gl", "g.page") or host.endswith((".goo.gl", ".g.page")) or "google" in host.split(".")


def check_brief(brief: dict) -> dict[str, dict]:
    """Validate the brief and return its sources by id."""
    if not isinstance(brief, dict) or brief.get("schema") != 1:
        raise BriefError("brief: 'schema' must be 1")
    if brief.get("data_mode") not in ("synthetic", "owner", "public"):
        raise BriefError("brief: 'data_mode' must be 'synthetic', 'owner' or 'public'")
    business = brief.get("business")
    if not isinstance(business, dict) or not pick(business.get("name"), "en"):
        raise BriefError("brief: business.name is required")
    sources: dict[str, dict] = {}
    for s in brief.get("sources", []):
        if not s.get("id") or not pick(s.get("title"), "en"):
            raise BriefError("sources: every source needs an id and a title")
        if s["id"] in sources:
            raise BriefError(f"sources: duplicate id '{s['id']}'")
        url = s.get("url")
        if url and (urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname):
            raise BriefError(f"source '{s['id']}': the link must start with http:// or https://")
        sources[s["id"]] = s

    def cited(item: dict, where: str) -> None:
        refs = item.get("sources")
        if not isinstance(refs, list) or not refs:
            raise BriefError(f"{where}: a source is required. Remove the statement or cite it.")
        for ref in refs:
            if ref not in sources:
                raise BriefError(f"{where}: unknown source '{ref}'")

    for n, fact in enumerate(business.get("facts", []), 1):
        cited(fact, f"business fact {n}")
    for n, item in enumerate(brief.get("market", []), 1):
        cited(item, f"market statement {n}")
    for c in brief.get("competitors", []):
        name = pick(c.get("name"), "en")
        if not name or not pick(c.get("reason"), "en"):
            raise BriefError("competitors: each needs a name and a reason")
        for item in [c, *c.get("offers", [])]:
            cited(item, f"competitor '{name}'")
            if any(_is_google(sources[ref].get("url")) for ref in item["sources"]):
                raise BriefError(f"competitor '{name}': pages from Google are not accepted as a source")
    return sources


_XL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _xlsx_table(path: Path) -> list[list[str]]:
    """The first sheet of an .xlsx file as rows of text, with the standard library only. Formulas are not run."""
    try:
        book = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise BriefError("feedback: this is not a readable .xlsx file; save it as Excel Workbook or CSV UTF-8") from None
    with book:
        names = book.namelist()
        if sum(book.getinfo(n).file_size for n in names) > 10 * MAX_FILE:
            raise BriefError("feedback: the Excel file is too large once opened")
        shared = []
        if "xl/sharedStrings.xml" in names:
            for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml")).iter(f"{_XL}si"):
                shared.append("".join(node.text or "" for node in item.iter(f"{_XL}t")))
        sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheets:
            raise BriefError("feedback: the Excel file has no sheet")
        sheet = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in names else sheets[0]
        table = []
        for row in ElementTree.fromstring(book.read(sheet)).iter(f"{_XL}row"):
            cells: dict[int, str] = {}
            for cell in row.iter(f"{_XL}c"):
                ref = re.match(r"[A-Z]+", cell.get("r", "A"))
                col = 0
                for ch in ref.group(0) if ref else "A":
                    col = col * 26 + ord(ch) - 64
                kind, value = cell.get("t"), cell.find(f"{_XL}v")
                if kind == "s" and value is not None:
                    text = shared[int(value.text)] if value.text and value.text.isdigit() and int(value.text) < len(shared) else ""
                elif kind == "inlineStr":
                    text = "".join(node.text or "" for node in cell.iter(f"{_XL}t"))
                else:
                    text = value.text if value is not None and value.text else ""
                    if re.fullmatch(r"\d+\.0", text):
                        text = text[:-2]
                cells[col] = text
            if cells:
                table.append([cells.get(c, "") for c in range(1, max(cells) + 1)])
        return table


def _excel_date(value: str) -> str:
    """Excel stores dates as day numbers; turn a plain day number into YYYY-MM-DD."""
    if re.fullmatch(r"\d{5}(\.\d+)?", value):
        return date.fromordinal(date(1899, 12, 30).toordinal() + int(float(value))).isoformat()
    return value


def _records(path: Path):
    """Yield dicts with lower-case column names from CSV, Excel (.xlsx) or plain text (.txt)."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        table = _xlsx_table(path)
        if not table:
            raise BriefError("feedback: the Excel sheet is empty")
        header = [(h or "").strip().lower() for h in table[0]]
        if not {"text", "rating"} & set(header):
            raise BriefError("feedback: the first row needs a 'text' or 'rating' column")
        for line in table[1:]:
            record = dict(zip(header, line + [""] * (len(header) - len(line))))
            if record.get("occurred_at"):
                record["occurred_at"] = _excel_date(record["occurred_at"])
            yield record
        return
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise BriefError("feedback: save the file as 'CSV UTF-8' (or UTF-8 text) and try again") from None
    if suffix == ".txt":
        # Pasted reviews: one opinion per line, no rating, no date.
        for line in text.splitlines():
            yield {"text": line}
        return
    reader = csv.DictReader(io.StringIO(text, newline=""))
    reader.fieldnames = [(h or "").strip().lower() for h in reader.fieldnames or []]
    if not {"text", "rating"} & set(reader.fieldnames):
        raise BriefError("feedback: the file needs a 'text' or 'rating' column")
    yield from reader


def read_feedback(path: Path) -> tuple[list[dict], Counter]:
    """Read rating/text rows. Invalid and repeated rows are counted, never repaired."""
    if path.stat().st_size > MAX_FILE:
        raise BriefError("feedback: the file is larger than 5 MB")
    rows, skipped, seen, used = [], Counter(), set(), set()
    for n, raw in enumerate(_records(path), 1):
        if n > MAX_ROWS:
            raise BriefError(f"feedback: more than {MAX_ROWS} rows")
        cell = {k: (raw.get(k) or "").strip() for k in ("id", "rating", "text", "branch", "occurred_at")}
        body, rating = cell["text"][:MAX_TEXT], None
        if cell["rating"]:
            try:
                value = float(cell["rating"])
            except ValueError:
                value = 0
            if value not in (1, 2, 3, 4, 5):
                skipped["invalid_rating"] += 1
                continue
            rating = int(value)
        if not body and rating is None:
            skipped["empty"] += 1
            continue
        when = cell["occurred_at"][:10]
        try:
            when = date.fromisoformat(when).isoformat() if when else ""
        except ValueError:
            skipped["unreadable_date"] += 1
            when = ""
        # Two customers can write the same short words, so a repeat needs the same id, or the same words, day and branch.
        key = ("id", cell["id"]) if cell["id"] else ("row", body, rating, when, cell["branch"]) if when and body else None
        if key and key in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(key)
        row_id = cell["id"] or f"row-{n}"
        while row_id in used:
            row_id += "*"
        used.add(row_id)
        rows.append({"id": row_id, "rating": rating, "text": body, "date": when, "branch": cell["branch"]})
    return rows, skipped


def analyse(brief: dict, rows: list[dict], skipped: Counter | None = None) -> dict:
    sources = check_brief(brief)
    if rows and brief["data_mode"] == "public":
        raise BriefError("feedback: a public research example must not carry customer feedback about that business")
    if rows and brief["data_mode"] == "owner" and brief.get("feedback_permission") is not True:
        raise BriefError("feedback: the owner must confirm permission ('feedback_permission': true)")
    enough = len(rows) >= MIN_OPINIONS
    tally: dict[str, dict[int, list[str]]] = {}
    asked: dict[str, list[str]] = {}
    for row in rows if enough else []:
        for topic, sign in topics.classify(row["text"], row["rating"]).items():
            tally.setdefault(topic, {1: [], -1: []})[sign].append(row["id"])
        if REQUEST.search(row["text"]):
            for topic in topics.topics_in(row["text"]):
                asked.setdefault(topic, []).append(row["id"])
    measured = []
    for topic, t in tally.items():
        total = len(t[1]) + len(t[-1])
        if total >= MIN_MENTIONS:
            share = len(t[1]) / total
            measured.append({"topic": topic, "mentions": total, "positive": len(t[1]), "negative": len(t[-1]),
                             "complaint_ids": t[-1], "praise_ids": t[1],
                             "verdict": "weak" if share <= WEAK else "strong" if share >= STRONG else "mixed"})
    measured.sort(key=lambda m: (-m["mentions"], m["topic"]))
    weak = sorted((m for m in measured if m["verdict"] == "weak"), key=lambda m: (-m["negative"], m["topic"]))
    strong = sorted((m for m in measured if m["verdict"] == "strong"), key=lambda m: (-m["positive"], m["topic"]))

    revenue = [{"kind": "requested", "topic": k, "count": len(ids), "evidence_ids": ids, "sources": []}
               for k, ids in sorted(asked.items(), key=lambda kv: (-len(kv[1]), kv[0])) if len(ids) >= 2][:2]
    revenue += [{"kind": "strength", "topic": m["topic"], "count": m["positive"], "evidence_ids": m["praise_ids"],
                 "sources": []} for m in strong[:1]]
    offers = [o for c in brief.get("competitors", []) for o in c.get("offers", [])]
    if offers:
        revenue.append({"kind": "market_offer", "topic": None, "count": len(offers), "evidence_ids": [],
                        "sources": sorted({r for o in offers for r in o["sources"]})})

    ratings = [r["rating"] for r in rows if r["rating"] is not None]
    dates = sorted(r["date"] for r in rows if r["date"])
    n = len(rows)
    digest = hashlib.sha256(json.dumps([brief, rows], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {
        "schema": 1, "data_mode": brief["data_mode"], "business": pick(brief["business"]["name"], "en"),
        "input_sha256": digest,
        "coverage": {"level": "none" if n < MIN_OPINIONS else "low" if n < 30 else "moderate" if n < 100 else "higher",
                     "opinions": n, "rated": len(ratings), "from": dates[0] if dates else None,
                     "to": dates[-1] if dates else None, "undated": n - len(dates), "skipped": dict(skipped or {}),
                     "sources": len(sources)},
        "average_rating": round(sum(ratings) / len(ratings), 2) if enough and ratings else None,
        "topics": measured, "quality": [m["topic"] for m in weak[:3]], "strengths": [m["topic"] for m in strong[:3]],
        "revenue": revenue,
        "cards": cards(weak[:3], n),
        "identity_version": IDENTITY["version"],
    }


def cards(weak: list[dict], opinions: int) -> list[dict]:
    """One result card per problem: problem, evidence, proposed action, measure, and whether R&D is worth offering.

    Every field is either counted from the feedback or fixed wording; feedback text never writes a recommendation.
    """
    out = []
    for m in weak:
        share = m["negative"] / opinions if opinions else 0
        recurring = m["negative"] >= RD_MIN_COMPLAINTS or share >= RD_MIN_SHARE
        out.append({
            "problem": {"topic": m["topic"], "ar": topics.TOPICS[m["topic"]][0], "en": topics.TOPICS[m["topic"]][1]},
            "evidence": {"complaints": m["negative"], "mentions": m["mentions"], "opinions": opinions,
                         "share_of_opinions": round(share, 3), "feedback_ids": m["complaint_ids"][:10]},
            "action": {"ar": ADVICE[m["topic"]][0][0], "en": ADVICE[m["topic"]][0][1]},
            "team": {"ar": ADVICE[m["topic"]][1][0], "en": ADVICE[m["topic"]][1][1]},
            "measure": {"ar": MEASURE[m["topic"]][0], "en": MEASURE[m["topic"]][1]},
            "rd_offer": {"recommended": recurring,
                         "reason": "recurring" if recurring else "quick_fix_first",
                         "rule": f">= {RD_MIN_COMPLAINTS} complaints or >= {RD_MIN_SHARE:.0%} of opinions"},
            "status": "proposed",
        })
    return out


def revenue_text(item: dict, lang: str) -> tuple[str, str, str]:
    """(title, evidence, test) for one idea. Never an amount of money."""
    i, n = (0 if lang == "ar" else 1), item["count"]
    label = topics.TOPICS[item["topic"]][i] if item["topic"] else ""
    return {
        "requested": (
            (f"العملاء بيطلبوا: {label}", f"طلب واضح في {n} من الآراء.",
             "اسأل 10 عملاء هيدفعوا مقابل إيه، وبعدها جرّب اختيار واحد لمدة أسبوعين."),
            (f"Customers are asking about: {label}", f"{n} opinions contain a clear request.",
             "Ask 10 customers what they would pay for, then trial one option for two weeks.")),
        "strength": (
            (f"ابنِ على ميزة موجودة: {label}", f"عدد الآراء الإيجابية: {n}.",
             "اعمل عرض واحد حوالين الميزة دي، وقارن مبيعاته وربحه بفترة مشابهة."),
            (f"Build on a strength you have: {label}", f"{n} positive opinions.",
             "Create one offer around it and compare its sales and profit with a similar period.")),
        "market_offer": (
            ("فكرة من السوق بتصميمك إنت", f"عدد عروض وخدمات المنافسين اللي ليها مصدر: {n}.",
             "اختار فكرة تناسب فريقك وعملاءك، وجرّبها بطريقتك من غير نسخ."),
            ("A market idea, designed your way", f"Sourced services or offers from competitors: {n}.",
             "Pick one that suits your team and customers, and trial your own version without copying.")),
    }[item["kind"]][i]


def plan(result: dict, lang: str) -> list[tuple[str, str]]:
    i = 0 if lang == "ar" else 1
    weeks = [f"الأسبوع {n}" if lang == "ar" else f"Week {n}" for n in range(1, 5)]
    if result["coverage"]["level"] == "none":
        steps = (("اختار سؤال واحد عايز تجاوبه عن تجربة عملائك، واسأل الفريق رأيه.",
                  "Pick one question about your customers' experience, and ask the team for their view."),
                 ("اجمع آراء بإذن: كود QR أو تصدير تقييماتك. الهدف 30 رأي على الأقل.",
                  "Collect feedback with permission: a QR code or an export of your reviews. Aim for at least 30 opinions."),
                 ("شغّل الأشعة تاني على آرائك، واختار تحسين واحد.",
                  "Run the X-Ray again on your own feedback and choose one improvement."),
                 ("ابدأ التحسين، وسجّل القياس قبل وبعد.", "Start the improvement and record the measure before and after."))
        return list(zip(weeks, (s[i] for s in steps)))
    top = result["quality"][0] if result["quality"] else None
    if top:
        label = topics.TOPICS[top][i]
        first = (f"راجع شكاوى «{label}» مع الفريق، وسجّل القياس الحالي.",
                 f"Review the complaints about “{label}” with the team and record today's measure.")
        second, third = ADVICE[top]
    else:
        first = ("راجع النتيجة مع الفريق واختار تجربة واحدة تتحسن.",
                 "Review the result with the team and choose one experience to improve.")
        second = ("ثبّت اللي العملاء بيمدحوه كمعيار لكل الورديات.", "Make what customers praise the standard on every shift.")
        third = ("اسأل كل فرد في الفريق عن مهارة واحدة يحب يطورها.", "Ask each team member for one skill they would like to build.")
    fourth = ("قارن القياس قبل وبعد، وقرّر: نكمل، نعدّل، أو نوقف.", "Compare before and after, then decide: keep, change or stop.")[i]
    if result["revenue"]:
        fourth += " " + revenue_text(result["revenue"][0], lang)[2]
    return list(zip(weeks, (first[i], second[i], third[i], fourth)))


CSS = """:root{--teal:#0F5E5A;--ink:#12211F;--gold:#D99A1E;--line:#d9ded6;--muted:#5f5e59}
*{box-sizing:border-box}body{margin:0;background:#EEF1F0;color:var(--ink);font:16px/1.75 "IBM Plex Sans Arabic",system-ui,"Segoe UI",Arial,sans-serif}
main{max-width:900px;margin:auto;padding:28px 20px 48px}h1{color:var(--teal);font-size:clamp(28px,5vw,42px);line-height:1.25;margin:4px 0}
h2{color:var(--teal);font-size:23px;margin:38px 0 10px}h3{font-size:18px;margin:0 0 6px}p{margin:6px 0}
.banner{background:#f7e7c4;border:1px solid var(--gold);border-radius:10px;padding:10px 14px;font-weight:700;margin:0 0 18px}
.lead{background:var(--teal);color:#fff;border-radius:18px;padding:22px 24px;margin:20px 0}.lead h2{color:#fff;margin:0 0 6px}
.item{background:#FFFFFF;border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:10px 0}
.muted{color:var(--muted);font-size:14px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:start;padding:9px 10px;border-bottom:1px solid var(--line)}td.n{font-variant-numeric:tabular-nums}
blockquote{margin:8px 0;padding:0 12px;border-inline-start:3px solid var(--gold)}a{color:var(--teal)}ol,ul{padding-inline-start:22px}
.rafiq a{display:inline-block;font-weight:800;color:var(--teal);text-decoration:none;padding:4px 0}
.rafiq a:hover,.rafiq a:focus-visible{text-decoration:underline}a:focus-visible{outline:3px solid var(--gold);outline-offset:2px}
.rd{background:#eef4f1;border-inline-start:3px solid var(--teal);padding:8px 12px;border-radius:6px}
footer{border-top:1px solid var(--line);margin-top:40px;padding-top:14px;font-size:14px;color:var(--muted)}
@media print{body{background:#fff}.item{break-inside:avoid}}"""


def render(brief: dict, rows: list[dict], result: dict, lang: str) -> str:
    sources = check_brief(brief)
    order = {sid: n for n, sid in enumerate(sources, 1)}
    i, e, cov = (0 if lang == "ar" else 1), html.escape, result["coverage"]
    by_id = {r["id"]: r for r in rows}

    def t(key: str) -> str:
        return e(TEXT[key][i])

    def label(topic: str) -> str:
        return e(topics.TOPICS[topic][i])

    def v(value) -> str:
        return e(pick(value, lang))

    def refs(ids) -> str:
        return " ".join(f'<a href="#s{order[r]}">[{order[r]}]</a>' for r in ids)

    def section(key: str, body: str, empty: str) -> str:
        return f'<section id="{key}"><h2>{t(key)}</h2>{body or f"<p>{t(empty)}</p>"}</section>'

    def listed(items: list[str]) -> str:
        return f"<ul>{''.join(f'<li>{x}</li>' for x in items)}</ul>" if items else ""

    steps = plan(result, lang)
    out = [f'<!doctype html><html lang="{lang}" dir="{"rtl" if lang == "ar" else "ltr"}"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           f'<title>{v(brief["business"]["name"])} | {t("title")}</title><style>{CSS}</style></head><body><main>']
    brand = IDENTITY["headers"]["feedback-intelligence"][lang]
    out.append(f'<header class="rafiq"><a href="{e(IDENTITY["destination"])}" rel="noopener noreferrer" '
               f'aria-label="{e(brand)}">{e(brand)}</a></header>')
    if brief["data_mode"] != "owner":
        out.append(f'<p class="banner">{t(brief["data_mode"])}</p>')
    out.append(f'<p class="muted">{t("title")}</p><h1>{v(brief["business"]["name"])}</h1>'
               f'<div class="lead"><h2>{t("first")}</h2><p>{e(steps[0][1])}</p></div>')

    out.append(section("identity", listed([
        f'<b>{v(f["label"])}:</b> {v(f["value"])} {refs(f["sources"])}'
        + (f'<br><span class="muted">{t("conflict")}</span>' if f.get("conflict") else "")
        for f in brief["business"].get("facts", [])]), "none_facts"))
    out.append(section("market", listed([f'{v(m["statement"])} {refs(m["sources"])}' for m in brief.get("market", [])]),
                       "none_market"))
    out.append(section("competitors", "".join(
        f'<div class="item"><h3><bdi>{v(c["name"])}</bdi>'
        + ("" if c.get("confirmed") is True else f' <span class="muted">({t("suggested")})</span>')
        + f'</h3><p>{v(c["reason"])} {refs(c["sources"])}</p>'
        + listed([f'{v(o["text"])} {refs(o["sources"])}' for o in c.get("offers", [])]) + "</div>"
        for c in brief.get("competitors", [])), "none_comp"))

    body = ""
    if cov["level"] != "none":
        avg = result["average_rating"]
        counted = f'عدد الآراء: {cov["opinions"]}.' if lang == "ar" else f'{cov["opinions"]} opinions.'
        if avg is not None:
            counted += f" متوسط التقييم: {avg} من 5." if lang == "ar" else f" Average rating: {avg} of 5."
        body = f"<p>{counted}</p>"
        if result["topics"]:
            head = "".join(f"<th scope=\"col\">{t(k)}</th>" for k in ("topic", "mentions", "praise", "complaint"))
            lines = "".join(f'<tr><td>{label(m["topic"])}</td><td class="n">{m["mentions"]}</td>'
                            f'<td class="n">{m["positive"]}</td><td class="n">{m["negative"]}</td></tr>' for m in result["topics"])
            body += f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{lines}</tbody></table></div>'
    out.append(section("voice", body, "none_voice"))

    body = ""
    for topic in result["quality"]:
        m = next(x for x in result["topics"] if x["topic"] == topic)
        why = (f'{m["negative"]} سلبي من {m["mentions"]} مرات ذكر' if lang == "ar" else
               f'{m["negative"]} negative of {m["mentions"]} mentions')
        quotes = "".join(f'<blockquote dir="auto">{e(scrub(by_id[x]["text"])[:180])} <span class="muted">({e(x)})</span></blockquote>'
                         for x in m["complaint_ids"][:2])
        card = next(c for c in result["cards"] if c["problem"]["topic"] == topic)
        rd = f'<p class="rd">{t("rd")}</p>' if card["rd_offer"]["recommended"] else ""
        body += (f'<div class="item"><h3>{t("problem")}: {label(topic)}</h3><p><b>{t("why")}:</b> {why}</p>{quotes}'
                 f'<p><b>{t("do")}:</b> {e(ADVICE[topic][0][i])}</p>'
                 f'<p><b>{t("measure")}:</b> {e(MEASURE[topic][i])}</p>{rd}</div>')
    out.append(section("quality", body, "none_quality"))

    body = ""
    for item in result["revenue"]:
        title, why, test = revenue_text(item, lang)
        body += (f'<div class="item"><h3>{e(title)}</h3><p><b>{t("why")}:</b> {e(why)} {refs(item["sources"])}</p>'
                 f'<p><b>{t("do")}:</b> {e(test)}</p></div>')
    out.append(section("revenue", f'<p>{t("ideas")}</p>{body}' if body else "", "none_revenue"))

    team = [f"<b>{label(k)}:</b> {e(ADVICE[k][1][i])}" for k in result["quality"]]
    if "staff" in result["strengths"]:
        team.append(t("coach"))
    out.append(section("team", listed(team), "none_team") + f'<p class="muted">{t("principle")}</p>')
    out.append(section("plan", f"<ol>{''.join(f'<li><b>{e(w)}:</b> {e(s)}</li>' for w, s in steps)}</ol>", "none_team"))

    limits = [f'{TEXT["confidence"][i]}: {LEVELS[cov["level"]][i]}. '
              + (f'الآراء: {cov["opinions"]}، المصادر: {cov["sources"]}.' if lang == "ar" else
                 f'Opinions: {cov["opinions"]}, sources: {cov["sources"]}.')]
    if cov["from"]:
        limits.append(f'{cov["from"]} / {cov["to"]}' + (f' ({TEXT["undated"][i]}: {cov["undated"]})' if cov["undated"] else ""))
    if cov["skipped"]:
        limits.append(("صفوف اتراجعت: " if lang == "ar" else "Rows flagged: ")
                      + ", ".join(f"{SKIPPED[k][i]} {n}" for k, n in sorted(cov["skipped"].items())))
    out.append(section("coverage", listed([e(x) for x in limits + [x[i] for x in LIMITS]]), "none_evidence"))

    items = ""
    for sid, s in sources.items():
        title = f'<a href="{e(s["url"])}" rel="noopener noreferrer">{v(s["title"])}</a>' if s.get("url") else v(s["title"])
        items += f'<li id="s{order[sid]}">{title} <span class="muted">({v(s.get("date")) or t("undated")})</span></li>'
    out.append(section("evidence", f"<ol>{items}</ol>" if items else "", "none_evidence"))
    sign = IDENTITY["signatures"]["feedback-intelligence"][lang]
    out.append(f'<footer><p>{e(sign)}</p><a href="{PROJECT}">Powered by Coffee Feedback Intelligence</a></footer>'
               '</main></body></html>')
    return "".join(out)


def quick_brief(business: str, language: str, permission: bool) -> dict:
    """A minimal owner brief for feedback-only analysis: no market or competitor claims at all."""
    return {"schema": 1, "language": language, "data_mode": "owner", "feedback_permission": permission,
            "business": {"name": business, "facts": []}, "market": [], "competitors": [],
            "sources": [{"id": "owner", "title": {"ar": "ملف الآراء من صاحب النشاط", "en": "Feedback file from the owner"},
                         "date": date.today().isoformat()}]}


def run(brief_path: Path | None, feedback_path: Path | None, out: Path, language: str | None = None,
        business: str | None = None, permission: bool = False) -> dict:
    if brief_path is None:
        if not business:
            raise BriefError("give --brief, or --business with the business name for a feedback-only report")
        brief = quick_brief(business, language or "ar", permission)
    else:
        try:
            brief = json.loads(Path(brief_path).read_text(encoding="utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BriefError(f"brief: not valid JSON ({exc})") from None
    check_brief(brief)
    lang = language or brief.get("language", "ar")
    if lang not in ("ar", "en"):
        raise BriefError("brief: 'language' must be 'ar' or 'en'")
    rows, skipped = read_feedback(Path(feedback_path)) if feedback_path else ([], Counter())
    result = analyse(brief, rows, skipped)
    page = render(brief, rows, result, lang)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(page, encoding="utf-8", newline="\n")
    (out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Create a Rafiq Business X-Ray report on this computer.")
    ap.add_argument("--brief", type=Path, help="brief.json; leave out for a feedback-only report with --business")
    ap.add_argument("--business", help="business name, for a feedback-only report without brief.json")
    ap.add_argument("--permission", action="store_true",
                    help="the owner confirms they may use this feedback (needed with --business)")
    ap.add_argument("--feedback", type=Path,
                    help="CSV UTF-8 or Excel .xlsx with rating and/or text (optional id, branch, occurred_at), "
                         "or .txt with one opinion per line")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--language", choices=("ar", "en"))
    args = ap.parse_args(argv)
    try:
        result = run(args.brief, args.feedback, args.out, args.language, args.business, args.permission)
    except (BriefError, OSError) as exc:
        print(f"X-Ray stopped: {exc}", file=sys.stderr)
        return 2
    cov = result["coverage"]
    print(f"Report: {args.out / 'report.html'}")
    print(f"Opinions: {cov['opinions']}  Confidence: {cov['level']}  Improvements: {len(result['quality'])}  "
          f"Revenue ideas: {len(result['revenue'])}")
    for card in result["cards"]:
        print(f"Problem: {card['problem']['en']} | complaints {card['evidence']['complaints']} of "
              f"{card['evidence']['opinions']} opinions | R&D worth offering: {card['rd_offer']['recommended']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
