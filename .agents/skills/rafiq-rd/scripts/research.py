"""Rafiq R&D research tools: real literature search, DOI verification, evidence grading, solution cards.

Standard library only. Runs on the owner's computer. The only network calls are to public scholarly metadata APIs:

    python research.py search  --query "restaurant order waiting time" --out research/   (OpenAlex, then Crossref)
    python research.py verify  --sources research/sources.json                            (Crossref + OpenAlex per DOI)
    python research.py cards   --cards cards.json --sources research/sources.json --out research/

Nothing about the business is sent: only the search words the owner approved. If the network or an API is not
available, the log says plainly that no live literature search was performed, and nothing is invented.

Access rules checked 2026-12-20: OpenAlex needs a free API key for real use (OPENALEX_API_KEY; without one the daily
allowance is small); single-work lookups are free, searches cost credits. Crossref asks for a contact e-mail
(RAFIQ_RD_MAILTO) for its polite pool and limits list queries to a few per second; this script waits between calls.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
IDENTITY = json.loads((HERE / "identity.json").read_text(encoding="utf-8"))
USER_AGENT = "RafiqRD/1.0 (+https://github.com/Talal16/-coffee-feedback-intelligence)"
DOI = re.compile(r"^10\.\d{4,9}/\S+$")
MAX_RESPONSE = 5_000_000  # bytes; a scholarly metadata page is far smaller
PAUSE = 1.1  # seconds between calls, under Crossref's public list-query limit
OLD_AFTER_YEARS = 10

# Evidence levels, strongest first. Graded from metadata only: always confirm by reading the paper.
LEVELS = {
    "systematic_review": "Systematic review or meta-analysis",
    "experiment": "Experimental or randomised study",
    "observational": "Observational or quasi-experimental study",
    "case_study": "Case study",
    "preprint": "Preprint (not peer reviewed)",
    "official_statistics": "Official statistics or institutional report",
    "unclassified": "Not classified from metadata: read the paper",
}
_RULES = (
    ("systematic_review", r"systematic review|meta-?analys|scoping review|umbrella review"),
    # Natural and quasi-experiments use observational data: graded as observational, never as experiments.
    ("observational", r"natural experiment|quasi[ -]?experiment|difference[ -]in[ -]differences|regression discontinuity"),
    ("experiment", r"randomi[sz]ed|controlled trial|field experiment|lab(oratory)? experiment|a/b test|\brct\b"),
    ("case_study", r"case study|case of|a case"),
    ("observational", r"cohort|cross-sectional|panel data|survey|observational|regression"),
)
BANNED_METRICS = re.compile(r"layoff|lay off|headcount reduction|fewer (staff|employees)|تسريح|تقليل العمالة", re.I)


class ResearchError(ValueError):
    pass


def fetch_json(url: str, timeout: float = 20) -> dict:
    """GET a JSON document. Replaced in tests; the only network function in this file."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https hosts only)
        body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ValueError("response too large")
    return json.loads(body.decode("utf-8"))


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def clean_doi(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    value = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", value, flags=re.I)
    return value.lower() if DOI.match(value) else None


def grade(title: str, kind: str | None, venue: str | None, abstract: str = "") -> str:
    text = normalize(f"{title} {abstract}")
    if kind in ("preprint", "posted-content") or (venue or "").lower() in ("arxiv", "ssrn", "biorxiv", "medrxiv",
                                                                            "research square"):
        return "preprint"
    if kind in ("report", "dataset") and not text:
        return "official_statistics"
    for level, pattern in _RULES:
        if re.search(pattern, text):
            return level
    if kind == "review":
        return "systematic_review" if "systematic" in text else "unclassified"
    return "unclassified"


def _abstract(inverted: dict | None) -> str:
    if not inverted:
        return ""
    words = sorted((pos, word) for word, places in inverted.items() for pos in places)
    return " ".join(word for _, word in words)[:2000]


def _openalex_url(query: str, limit: int, since: int | None) -> str:
    params = {"search": query, "per-page": limit,
              "select": "id,doi,title,publication_year,type,cited_by_count,is_retracted,authorships,"
                        "primary_location,abstract_inverted_index"}
    if since:
        params["filter"] = f"from_publication_date:{since}-01-01"
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    return "https://api.openalex.org/works?" + urlencode(params)


def _from_openalex(w: dict) -> dict:
    loc = w.get("primary_location") or {}
    venue = ((loc.get("source") or {}).get("display_name")) or None
    abstract = _abstract(w.get("abstract_inverted_index"))
    return {
        "title": w.get("title") or "", "authors": [a["author"]["display_name"] for a in w.get("authorships", [])[:5]
                                                   if a.get("author")],
        "year": w.get("publication_year"), "doi": clean_doi(w.get("doi")), "venue": venue, "type": w.get("type"),
        "cited_by": w.get("cited_by_count"), "retracted": bool(w.get("is_retracted")),
        "url": loc.get("landing_page_url") or w.get("id"), "openalex_id": w.get("id"),
        "evidence_level": grade(w.get("title") or "", w.get("type"), venue, abstract),
        "abstract_excerpt": abstract[:400], "verified": "not_checked",
    }


def _crossref_url(path: str, **params) -> str:
    if os.environ.get("RAFIQ_RD_MAILTO"):
        params["mailto"] = os.environ["RAFIQ_RD_MAILTO"]
    return f"https://api.crossref.org/{path}" + (("?" + urlencode(params)) if params else "")


def _from_crossref(item: dict) -> dict:
    title = (item.get("title") or [""])[0]
    parts = (item.get("issued") or {}).get("date-parts") or [[None]]
    venue = (item.get("container-title") or [None])[0]
    kind = item.get("type")
    return {
        "title": title, "authors": [" ".join(x for x in (a.get("given"), a.get("family")) if x)
                                    for a in item.get("author", [])[:5]],
        "year": parts[0][0] if parts and parts[0] else None, "doi": clean_doi(item.get("DOI")), "venue": venue,
        "type": kind, "cited_by": item.get("is-referenced-by-count"),
        "retracted": any(u.get("type") == "retraction" for u in item.get("update-to", [])),
        "url": item.get("URL"), "evidence_level": grade(title, kind, venue, item.get("abstract", "")),
        "abstract_excerpt": re.sub(r"<[^>]+>", " ", item.get("abstract", ""))[:400], "verified": "not_checked",
    }


def search(query: str, limit: int = 10, since: int | None = None) -> dict:
    """Search OpenAlex; fall back to Crossref. Returns a log that says exactly what ran."""
    query = " ".join(query.split())
    if not 3 <= len(query) <= 200:
        raise ResearchError("query: use 3 to 200 characters of research words, no business names or customer data")
    log = {"query": query, "since": since, "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "attempts": [], "live_search": False, "sources": []}
    for name, url, parse, key in (
            ("openalex", _openalex_url(query, limit, since), _from_openalex, "results"),
            ("crossref", _crossref_url("works", **{"query.bibliographic": query, "rows": limit,
                                                   **({"filter": f"from-pub-date:{since}"} if since else {})}),
             _from_crossref, None)):
        try:
            data = fetch_json(url)
            items = data[key] if key else data["message"]["items"]
            log["attempts"].append({"api": name, "status": "ok", "results": len(items)})
            log["sources"] = [parse(i) for i in items]
            log["live_search"] = True
            log["api"] = name
            break
        except (HTTPError, URLError, TimeoutError, KeyError, ValueError, OSError) as exc:
            log["attempts"].append({"api": name, "status": "failed", "error": type(exc).__name__ +
                                    (f" {exc.code}" if isinstance(exc, HTTPError) else "")})
            time.sleep(PAUSE if name == "openalex" else 0)
    if not log["live_search"]:
        log["note"] = ("No live literature search was performed: every scholarly API call failed. "
                       "Use the research plan instead and do not cite any source as retrieved.")
    for n, s in enumerate(log["sources"], 1):
        s["id"] = f"R{n}"
    _flag(log["sources"])
    return log


def _flag(sources: list[dict]) -> None:
    this_year = date.today().year
    for s in sources:
        flags = []
        if s.get("retracted"):
            flags.append("retracted: do not use")
        if s.get("year") and this_year - int(s["year"]) > OLD_AFTER_YEARS:
            flags.append(f"older than {OLD_AFTER_YEARS} years: check it still applies")
        if s.get("evidence_level") == "preprint":
            flags.append("not peer reviewed")
        if not s.get("doi"):
            flags.append("no DOI: verify the link by hand")
        s["flags"] = flags


def _similar(a: str, b: str) -> float:
    x, y = set(normalize(a).split()), set(normalize(b).split())
    return len(x & y) / max(1, len(x | y))


def verify(sources: list[dict]) -> list[dict]:
    """Check every DOI against Crossref (and OpenAlex if Crossref fails). Title must match, or it is a mismatch."""
    for s in sources:
        doi = clean_doi(s.get("doi"))
        if not doi:
            s["verified"] = "no_doi"
            continue
        record = None
        for url, parse in ((_crossref_url(f"works/{quote(doi, safe='/')}"), lambda d: _from_crossref(d["message"])),
                           (f"https://api.openalex.org/works/doi:{quote(doi, safe='/')}", _from_openalex)):
            try:
                record = parse(fetch_json(url))
                break
            except HTTPError as exc:
                if exc.code == 404:
                    continue
            except (URLError, TimeoutError, KeyError, ValueError, OSError):
                continue
            finally:
                time.sleep(PAUSE / 4)
        if record is None:
            s["verified"] = "not_found_or_unreachable"
        elif _similar(record["title"], s.get("title", "")) < 0.6:
            s["verified"] = "title_mismatch"
            s["registry_title"] = record["title"]
        else:
            s["verified"] = "verified"
            s["year"] = s.get("year") or record["year"]
            s["retracted"] = s.get("retracted") or record["retracted"]
        s["verified_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _flag(sources)
    return sources


CARD_FIELDS = ("problem", "research_insight", "proposed_action", "cost", "effort", "measurement", "evidence",
               "next_step")
EXPERIMENT_FIELDS = ("hypothesis", "baseline", "intervention", "comparison", "duration", "metrics",
                     "data_collection", "decision_rule", "confounders", "stop_conditions", "owner_approval")


def check_cards(cards: list[dict], sources: list[dict]) -> list[str]:
    """Return problems. An empty list means the cards can be shown to the owner."""
    usable = {s["id"]: s for s in sources if s.get("verified") == "verified" and not s.get("retracted")}
    problems = []
    if not 1 <= len(cards) <= 3:
        problems.append("give one to three solution cards")
    for n, card in enumerate(cards, 1):
        where = f"card {n}"
        for field in CARD_FIELDS:
            if not card.get(field):
                problems.append(f"{where}: '{field}' is missing")
        for ref in card.get("evidence") or []:
            if ref not in usable:
                problems.append(f"{where}: evidence '{ref}' is not a verified, unretracted source")
        cost = card.get("cost") or {}
        if isinstance(cost, dict) and cost.get("amount") is not None and cost.get("basis") not in ("owner", "quote",
                                                                                                    "estimate"):
            problems.append(f"{where}: a cost amount needs a basis: owner, quote or estimate")
        exp = card.get("experiment")
        if not isinstance(exp, dict):
            problems.append(f"{where}: 'experiment' (pilot design) is missing")
            continue
        for field in EXPERIMENT_FIELDS:
            if not exp.get(field):
                problems.append(f"{where}: experiment '{field}' is missing")
        baseline = exp.get("baseline") or {}
        if isinstance(baseline, dict) and baseline.get("value") is not None and baseline.get("source") in (None, ""):
            problems.append(f"{where}: a baseline value needs its source, or leave the value empty and say how to measure it")
        if BANNED_METRICS.search(json.dumps(card, ensure_ascii=False)):
            problems.append(f"{where}: staff cuts are not a Rafiq success metric")
        if re.search(r"\bprove[sn]?\b|يثبت|إثبات", str(exp.get("decision_rule", "")), re.I) and \
                exp.get("comparison") in (None, "", "before_after"):
            problems.append(f"{where}: a before/after pilot cannot prove the cause; reword the decision rule")
    return problems


GUESS = {"ar": "(تقدير من بيانات النشر، اقرأ الورقة للتأكد؛ DOI متحقق منه = الورقة موجودة، مش إن الادعاء صحيح)",
         "en": "(estimated from metadata, confirm by reading; a verified DOI means the paper exists, not that the claim holds)"}


def render_cards(cards: list[dict], sources: list[dict], lang: str = "ar") -> str:
    e, by_id = html.escape, {s["id"]: s for s in sources}
    head = IDENTITY["headers"]["rd"][lang]
    labels = {"ar": ("المشكلة", "ما تقوله الأبحاث", "الإجراء المقترح", "التكلفة", "المجهود", "القياس", "الأدلة",
                     "الخطوة التالية", "خطة التجربة"),
              "en": ("Problem", "Research insight", "Proposed action", "Cost", "Effort", "Measurement", "Evidence",
                     "Next step", "Pilot plan")}[lang]
    out = [f'<!doctype html><html lang="{lang}" dir="{"rtl" if lang == "ar" else "ltr"}"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           f'<title>{e(head)}</title><style>body{{margin:0;background:#F5EDE3;color:#2B1E17;font:16px/1.7 system-ui,'
           'sans-serif}main{max-width:860px;margin:auto;padding:24px 18px}.card{background:#fffdf9;border:1px solid '
           '#ddd6cb;border-radius:14px;padding:16px 18px;margin:14px 0}h2{color:#0F5E5A;margin:0 0 8px}a{color:#0F5E5A}'
           '.rafiq a{font-weight:800;text-decoration:none}.muted{color:#5f5e59;font-size:14px}footer{margin-top:28px;'
           'font-size:14px;color:#5f5e59}</style></head><body><main>',
           f'<header class="rafiq"><a href="{e(IDENTITY["destination"])}" rel="noopener noreferrer">{e(head)}</a></header>']
    for card in cards:
        def text(v):
            if isinstance(v, dict):
                return " · ".join(f"{k}: {x}" for k, x in v.items() if x not in (None, ""))
            return str(v)
        refs = "".join(
            f'<li><a href="https://doi.org/{e(by_id[r]["doi"])}" rel="noopener noreferrer">{e(by_id[r]["title"])}</a> '
            f'<span class="muted">({e(str(by_id[r].get("year") or ""))}, '
            f'{e(LEVELS[by_id[r]["evidence_level"]])} {e(GUESS[lang])}{"; " + e("; ".join(by_id[r]["flags"])) if by_id[r]["flags"] else ""})'
            '</span></li>' for r in card["evidence"])
        rows = [(labels[1], text(card["research_insight"])), (labels[2], text(card["proposed_action"])),
                (labels[3], text(card["cost"])), (labels[4], text(card["effort"])), (labels[5], text(card["measurement"]))]
        exp = "".join(f"<li><b>{e(k)}:</b> {e(text(v))}</li>" for k, v in card["experiment"].items())
        out.append(f'<section class="card"><h2>{labels[0]}: {e(text(card["problem"]))}</h2>'
                   + "".join(f"<p><b>{e(k)}:</b> {e(v)}</p>" for k, v in rows)
                   + f"<p><b>{labels[6]}:</b></p><ol>{refs}</ol><p><b>{labels[8]}:</b></p><ul>{exp}</ul>"
                   + f"<p><b>{labels[7]}:</b> {e(text(card['next_step']))}</p></section>")
    out.append(f'<footer><p>{e(IDENTITY["signatures"]["rd"][lang])}</p><a href="{e(IDENTITY["attribution"]["url"])}">'
               f'{e(IDENTITY["attribution"]["text"])}</a></footer></main></body></html>')
    return "".join(out)


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rafiq R&D research tools")
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("search")
    s.add_argument("--query", required=True)
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--since", type=int)
    s.add_argument("--out", type=Path, required=True)
    v = sub.add_parser("verify")
    v.add_argument("--sources", type=Path, required=True)
    c = sub.add_parser("cards")
    c.add_argument("--cards", type=Path, required=True)
    c.add_argument("--sources", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--language", choices=("ar", "en"), default="ar")
    args = ap.parse_args(argv)
    try:
        if args.command == "search":
            log = search(args.query, max(1, min(args.limit, 25)), args.since)
            _write(args.out / "search-log.json", {k: v for k, v in log.items() if k != "sources"})
            _write(args.out / "sources.json", log["sources"])
            print("Live search: " + ("yes via " + log["api"] if log["live_search"] else "NO, " + log["note"]))
            for src in log["sources"]:
                print(f"{src['id']} [{src['evidence_level']}] {src['year']} {src['title'][:90]} doi:{src['doi']}")
        elif args.command == "verify":
            sources = verify(json.loads(args.sources.read_text(encoding="utf-8")))
            _write(args.sources, sources)
            for src in sources:
                print(f"{src['id']} {src['verified']} {'; '.join(src['flags'])}")
        else:
            cards = json.loads(args.cards.read_text(encoding="utf-8"))
            sources = json.loads(args.sources.read_text(encoding="utf-8"))
            problems = check_cards(cards, sources)
            if problems:
                print("Cards not ready:\n  " + "\n  ".join(problems), file=sys.stderr)
                return 2
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "solution-cards.html").write_text(render_cards(cards, sources, args.language), encoding="utf-8")
            _write(args.out / "solution-cards.json", {"identity_version": IDENTITY["version"], "cards": cards})
            print(f"Cards: {args.out / 'solution-cards.html'}")
    except (ResearchError, OSError, json.JSONDecodeError) as exc:
        print(f"Rafiq R&D stopped: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
