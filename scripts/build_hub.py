"""Build the public Rafiq hub: a static Arabic and English site from the public registries.

    python scripts/build_hub.py                 # writes apps/hub/dist
    python -m http.server 8090 --bind 127.0.0.1 --directory apps/hub/dist

Standard library only. The site has no server, accounts, cookies, analytics or founder area. Everything in it comes
from the public files listed in SOURCES, so private records have no path into it.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".agents" / "skills" / "rafiq-business-xray" / "scripts"))
import xray  # noqa: E402

REPO = "https://github.com/Talal16/-coffee-feedback-intelligence"
PRODUCT = ROOT / "docs" / "product"
DEMO = ROOT / "examples" / "business-xray"
STATIC = ROOT / "apps" / "hub" / "static"
SOURCES = (PRODUCT / "RAFIQ_PRODUCTS.json", PRODUCT / "RAFIQ_SKILLS.json", PRODUCT / "RAFIQ_RESULTS.json",
           PRODUCT / "RAFIQ_PLATFORMS.json", ROOT / "docs" / "brand" / "rafiq-identity.json",
           ROOT / "docs" / "CONTACT.md", DEMO, STATIC, ROOT / "docs" / "brand" / "2a-ra-eyes.svg")
OUT_MARK = ".rafiq-hub"

# slug: (Arabic name, English name, shown in the top menu)
PAGES = {
    "": ("الرئيسية", "Home", False), "xray": ("أشعة الأعمال", "Business X-Ray", True),
    "products": ("المنتجات", "Products", True), "results": ("النتائج", "Results", True),
    "skills": ("المهارات", "Skills", True), "pricing": ("الأسعار", "Pricing", True), "try": ("جرّب رفيق", "Try Rafiq", False),
    "solutions": ("حلول الأعمال", "Business solutions", False), "stories": ("قصص النجاح", "Success stories", False),
    "support": ("الدعم", "Support", False), "workspace": ("مساحة العميل", "Customer workspace", False),
}
STATUS = {"beta": ("تجريبي", "Beta"), "source": ("بيشتغل على جهازك", "Runs on your computer"), "live": ("متاح", "Live"),
          "verified": ("اتجرب: بيتثبت وبيظهر في المساعد", "Tested: it installs and the agent lists it"), "documented": ("حسب توثيق المزود، لسه ما اتجربش", "Documented by the provider, not yet tested")}
AGENTS = {"claude-code": "Claude Code", "codex": "Codex", "antigravity": "Google Antigravity"}
IDENTITY = json.loads((ROOT / "docs" / "brand" / "rafiq-identity.json").read_text(encoding="utf-8"))
PLATFORM_STATUS = {"verified": ("اتجرب", "Tested"), "documented": ("حسب توثيق المزود، لسه ما اتجربش", "From the provider's docs, not yet tested"),
                   "pending": ("مستني موافقة", "Waiting for approval")}
QUICK = "python scripts/xray.py --business \"{name}\" --permission --feedback reviews.xlsx --out report"
OPTIONS = {"growth_endpoint": None}  # set by --growth-endpoint; off by default
PROMPT = ("أنا صاحب نشاط. اعمل لي أشعة رفيق للأعمال. اسألني الأول عن اسم النشاط ونوعه ومدينته، وأهم قرار محتاج مساعدة فيه.",
          "I own a business. Make me a Rafiq Business X-Ray. First ask for its name, type and city, and the main decision I need help with.")


def e(value) -> str:
    return html.escape(str(value))


def load(name: str) -> dict:
    return json.loads((PRODUCT / name).read_text(encoding="utf-8"))


class Page:
    """Writes one page in one language. Links are relative, so the site also opens straight from a folder."""

    def __init__(self, lang: str, slug: str):
        self.lang, self.slug, self.i = lang, slug, (0 if lang == "ar" else 1)
        self.up = "../" * ((lang == "en") + bool(slug))

    def t(self, ar: str, en: str) -> str:
        return (ar, en)[self.i]

    def pick(self, value: dict) -> str:
        return e(value[self.lang])

    def to(self, slug: str, lang: str | None = None) -> str:
        return self.up + ("en/" if (lang or self.lang) == "en" else "") + (f"{slug}/" if slug else "") + "index.html"

    def button(self, slug: str, ar: str, en: str, kind: str = "primary") -> str:
        return f'<a class="button {kind}" href="{self.to(slug)}">{self.t(ar, en)}</a>'

    def head(self, ar: str, en: str, lead_ar: str, lead_en: str, extra: str = "") -> str:
        return f'<section class="intro"><h1>{self.t(ar, en)}</h1><p class="lead">{self.t(lead_ar, lead_en)}</p>{extra}</section>'

    def list(self, *pairs: tuple[str, str]) -> str:
        return "<ul>" + "".join(f"<li>{self.t(*p)}</li>" for p in pairs) + "</ul>"

    def code(self, *lines: str) -> str:
        return "".join(f'<pre dir="ltr"><code>{e(x)}</code></pre>' for x in lines)

    def platform(self) -> str:
        """Logo target: the founder-confirmed canonical platform URL, else this hub's home page (never invented)."""
        return e(IDENTITY["platform_url"]["canonical"] or self.to(""))

    def connect(self) -> str:
        endpoint = OPTIONS["growth_endpoint"]
        return f"; connect-src {e(endpoint.split('/api/')[0])}" if endpoint else ""

    def growth_script(self) -> str:
        endpoint = OPTIONS["growth_endpoint"]
        return (f'<script src="{self.up}rafiq-growth.js" data-endpoint="{e(endpoint)}" data-product="hub" '
                f'data-platform="website" defer></script>') if endpoint else ""

    def privacy_line(self) -> str:
        if OPTIONS["growth_endpoint"]:
            return self.t("الموقع بيعد زيارات الصفحات ونقرات التثبيت كأرقام مجمعة بس: من غير كوكيز ولا معرّف ليك.",
                          "This site counts page views and install clicks as totals only: no cookies and no identifier for you.")
        return self.t('الموقع ده مش بيستخدم كوكيز ولا تتبع.', 'This site uses no cookies or tracking.')

    def shell(self, body: str, description: str) -> str:
        name = PAGES[self.slug][self.i]
        title = f"{self.t('رفيق', 'Rafiq')} | {name}"
        other = "en" if self.lang == "ar" else "ar"

        def link(slug: str) -> str:
            here = ' aria-current="page"' if slug == self.slug else ""
            return f'<a href="{self.to(slug)}"{here}>{PAGES[slug][self.i]}</a>'

        top = "".join(link(s) for s, p in PAGES.items() if p[2])
        rest = "".join(link(s) for s in PAGES)
        return f"""<!doctype html>
<html lang="{self.lang}" dir="{'rtl' if self.lang == 'ar' else 'ltr'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'{self.connect()}">
<meta name="referrer" content="strict-origin-when-cross-origin"><title>{e(title)}</title><meta name="description" content="{e(description)}">
<link rel="icon" href="{self.up}rafiq.svg" type="image/svg+xml"><link rel="stylesheet" href="{self.up}hub.css">{self.growth_script()}<script src="{self.up}hub.js" defer></script></head>
<body><a class="skip" href="#main">{self.t('انتقل للمحتوى', 'Skip to content')}</a>
<header class="wrap top"><a class="brand" href="{self.platform()}" aria-label="{self.t('رفيق — المنصة الرئيسية', 'Rafiq — platform home')}"><img src="{self.up}rafiq.svg" alt="" width="44" height="44"><span>{self.t('رفيق', 'Rafiq')}</span></a>
<nav aria-label="{self.t('القائمة الرئيسية', 'Main menu')}">{top}</nav><a class="lang" lang="{other}" href="{self.to(self.slug, other)}">{'English' if other == 'en' else 'العربية'}</a></header>
<main id="main" class="wrap">{body}</main>
<footer class="wrap foot"><p class="motto">{self.t('الذكاء الاصطناعي للنمو، وليس للاستغناء عن البشر.', 'AI for growth, not replacement.')}</p>
<nav aria-label="{self.t('كل الصفحات', 'All pages')}">{rest}</nav>
<p><a href="{REPO}">Powered by Coffee Feedback Intelligence</a> · {self.t('أسّسه ويقوده', 'Initiated and led by')} <a href="https://www.linkedin.com/in/talal-eljazwy">Talal Ibrahim</a></p>
<p>{self.privacy_line()}</p></footer></body></html>
"""


def home(p: Page, d: dict) -> tuple[str, str]:
    five = (("أشعة الأعمال", "Business X-Ray", "صورة كاملة بخطوة أولى واضحة.", "The whole picture, with a clear first step."),
            ("خريطة المنافسين", "Competitor map", "مين بيخدم نفس عملائك، وبيقدم إيه.", "Who serves the same customers, and what they offer."),
            ("صوت العميل", "Customer voice", "إيه اللي بيتكرر في الآراء، وكام مرة.", "What opinions keep repeating, and how often."),
            ("فرص الإيراد", "Revenue finder", "أفكار ليها دليل تجربها قبل ما تصرف.", "Ideas with evidence, to test before you spend."),
            ("خطة النمو", "Growth plan", "30 يوم، خطوة كل أسبوع.", "30 days, one step a week."))
    cards = "".join(f"<li><h3>{p.t(a, b)}</h3><p>{p.t(c, f)}</p></li>" for a, b, c, f in five)
    body = f"""<section class="hero"><div><h1>{p.t('اعرف نشاطك محتاج إيه الأول.', 'Know what your business needs first.')}</h1>
<p class="lead">{p.t('رفيق بيحول آراء عملائك ومعلومات السوق لقرار واضح وخطة 30 يوم، وكل نتيجة ليها دليل.', 'Rafiq turns customer feedback and market facts into a clear decision and a 30-day plan, with evidence for every finding.')}</p>
<div class="actions">{p.button('xray', 'شوف مثال لتقرير', 'See an example report')}{p.button('try', 'جرّب على نشاطك مجاناً', 'Try it on your business, free', 'secondary')}</div></div>
<img src="{p.up}rafiq.svg" alt="" width="240" height="240"></section>
<section><h2>{p.t('تقرير واحد مجاني، خمس نتايج', 'One free report, five results')}</h2><ul class="cards">{cards}</ul></section>
<section><h2>{p.t('بيشتغل إزاي', 'How it works')}</h2><ol class="steps">{"".join(f"<li><p>{p.t(a, b)}</p></li>" for a, b in (
    ("افتح رفيق في المساعد اللي بتستخدمه.", "Open Rafiq in the agent you use."),
    ("شارك آراء عملائك اللي مسموح لك تستخدمها.", "Share customer feedback you may use."),
    ("افهم المشاكل بالأرقام والدليل.", "Understand the problems, with counts and evidence."),
    ("خد خطوة عملية وطريقة قياس.", "Get a practical action and a measure."),
    ("لو محتاج، فعّل Rafiq R&amp;D للبحث العلمي.", "If needed, turn on Rafiq R&amp;D for research."),
    ("قيس النتيجة قبل وبعد.", "Measure the result before and after.")))}</ol></section>
<section class="split"><div><h2>{p.t('مش شات بوت عام', 'Not a generic chatbot')}</h2>{p.list(
    ("خطوات شغل ثابتة لأصحاب الأعمال.", "Fixed business workflows."), ("كل نتيجة مربوطة بآراء حقيقية.", "Every finding linked to real opinions."),
    ("بحث علمي بمراجع متحقق منها.", "Research with verified sources."), ("قياس التحسين بعد التنفيذ.", "Improvement measured after the change."),
    ("نفس هوية رفيق في كل مساعد.", "The same Rafiq identity in every agent."))}</div>
<div><h2>{p.t('خصوصيتك', 'Your privacy')}</h2>{p.list(
    ("التحليل بيشتغل على جهازك؛ السكربت مش بيبعت آراء عملائك لأي حد.", "The analysis runs on your computer; the script sends your customer feedback nowhere."),
    ("اللي بتكتبه في المحادثة بيعالجه مزود الذكاء الاصطناعي اللي بتستخدمه.", "What you type in the chat is processed by the AI provider you use."),
    ("Rafiq R&amp;D بيبعت كلمات البحث اللي توافق عليها بس لقواعد بيانات علمية عامة.", "Rafiq R&amp;D sends only the search words you approve to public research databases."),
    ("مفيش إحصائيات استخدام شغالة.", "No usage analytics are switched on."))}</div></section>
<section class="split"><div><h2>{p.t('ناس أقوى، نشاط أقوى', 'Stronger people, stronger business')}</h2>
<p>{p.t('كل توصية هدفها جودة أحسن أو إيراد جديد أو موظف بيتطور. إنت اللي بتقرر، ومفيش حاجة بتتنفذ من غير موافقتك.', 'Every recommendation aims for better quality, new revenue or a growing employee. You decide, and nothing happens without your approval.')}</p></div>
<div><h2>{p.t('محتاج مساعدة أكتر؟', 'Need more help?')}</h2><p>{p.t('اطلب نتيجة يراجعها متخصص، بنطاق وسعر متفق عليهم قبل البدء.', 'Request a result reviewed by a specialist, with scope and price agreed before work starts.')}</p>{p.button('results', 'شوف النتائج', 'See the results', 'secondary')}</div></section>"""
    return body, p.t("تقرير مجاني بالأدلة يوضح نشاطك محتاج إيه الأول.", "A free, evidence-linked report that shows what your business needs first.")


def xray_page(p: Page, d: dict) -> tuple[str, str]:
    rep = f"{p.up}reports/"
    body = p.head("أشعة رفيق للأعمال", "Rafiq Business X-Ray",
                  "تقرير بيتعمل على جهازك من معلوماتك وآراء عملائك. لو الدليل مش كفاية، بيقول كده.",
                  "A report made on your computer from your facts and customer feedback. When evidence is missing, it says so.")
    body += f"""<section><h2>{p.t('افتح مثال كامل', 'Open a full example')}</h2><div class="two">
<article><h3>{p.t('مقهى حبة النيل', 'Nile Bean Café')}</h3><p>{p.t('نشاط خيالي بآراء تجريبية. بيوضح الرحلة كاملة من الرأي للخطة.', 'An invented business with demo opinions. Shows the full path from feedback to plan.')}</p><a class="button primary" href="{rep}nile-bean-{p.lang}.html">{p.t('افتح التقرير', 'Open the report')}</a></article>
<article><h3>{p.t('سيلانترو', 'Cilantro')}</h3><p>{p.t('مثال بحثي من مصادر عامة فقط. سيلانترو مش عميل لرفيق ومش بتأيده. مفيش آراء عملاء، فالتقرير بيوضح إن صوت العميل غير معروف.', 'A research example from public sources only. Cilantro is not a Rafiq customer and does not endorse it. It has no customer feedback, so the report says the customer voice is unknown.')}</p><a class="button secondary" href="{rep}cilantro-{p.lang}.html">{p.t('افتح التقرير', 'Open the report')}</a></article></div></section>
<section><h2>{p.t('محتاج تجهز إيه', 'What you need')}</h2>{p.list(('اسم نشاطك ونوعه ومدينته.', 'The name, type and city of your business.'), ('ملف آراء مسموح لك تستخدمه، 30 رأي أو أكتر أحسن.', 'A feedback file you may use. 30 opinions or more is better.'), ('كمبيوتر عليه Python 3.12 أو أحدث.', 'A computer with Python 3.12 or later.'))}{p.button('try', 'ابدأ', 'Start')}</section>"""
    return body, p.t("شوف مثال كامل لأشعة رفيق للأعمال.", "See a full Rafiq Business X-Ray example.")


def products(p: Page, d: dict) -> tuple[str, str]:
    cards = ""
    for x in d["products"]:
        name = x["name"] if p.lang == "ar" else x["english"]
        text = x["description"] if p.lang == "ar" else x["description_en"]
        cards += (f'<article><p class="status">{STATUS[x["status"]][p.i]}</p><h2>{e(name)}</h2><p>{e(text)}</p>'
                  f'<a class="button secondary" href="{e(x["url"])}">{p.t("افتح", "Open")} {e(name)}</a></article>')
    return (p.head("منتجات رفيق", "Rafiq products", "كل منتج بيشتغل لوحده، ومش بينقل بياناتك لمنتج تاني.",
                   "Each product works on its own and does not move your data to another.") + f'<section class="two">{cards}</section>',
            p.t("كل منتجات رفيق المتاحة وحالتها.", "Every available Rafiq product and its status."))


def results(p: Page, d: dict) -> tuple[str, str]:
    rows = (("inputs", "محتاجين منك", "What we need"), ("deliverables", "هتستلم", "You receive"), ("delivery", "التسليم", "Delivery"),
            ("evidence", "الدليل", "Evidence"), ("acceptance", "مقبول لما", "Accepted when"), ("limitations", "الحدود", "Limits"),
            ("pricing_model", "التسعير", "Pricing"))
    items = options = ""
    for x in d["results"]:
        name = p.pick(x["name"])
        facts = "".join(f"<dt>{p.t(a, b)}</dt><dd>{p.pick(x[k])}</dd>" for k, a, b in rows)
        items += (f'<details id="{x["id"]}"><summary><span><b>{name}</b><span>{p.pick(x["problem"])}</span></span></summary>'
                  f'<dl>{facts}</dl><a class="button secondary" href="#request" data-result="{x["id"]}">{p.t("اطلب النتيجة دي", "Request this result")}</a></details>')
        options += f'<option value="{x["id"]}">{name}</option>'
    body = p.head("اطلب نتيجة", "Request a result", "كل خدمة ليها مخرجات وشروط قبول واضحة. الطلب مش التزام، ومفيش دفع على الموقع.",
                  "Each service has clear deliverables and acceptance terms. A request is not a commitment, and nothing is paid on this site.")
    body += f"""<section class="services">{items}</section><section id="request" class="panel"><h2>{p.t('جهّز طلبك', 'Prepare your request')}</h2>
<p>{p.t('الزرار بيفتح واتساب برسالة مكتوبة. إنت بتراجعها وتبعتها بنفسك، والموقع مش بيحفظ حاجة. بعدها طلال بيراجع الطلب ويرد بالنطاق والسعر.', 'The button opens WhatsApp with a written message. You review and send it yourself, and this site stores nothing. Talal then reviews the request and replies with scope and price.')}</p>
<form id="request-form" data-whatsapp="{e(d['whatsapp'])}" data-intro="{e(p.t('طلب نتيجة من رفيق', 'Rafiq result request'))}">
<label for="f-result">{p.t('النتيجة', 'Result')}</label><select id="f-result" name="result">{options}</select>
<label for="f-business">{p.t('اسم النشاط ونوعه', 'Business name and type')}</label><input id="f-business" name="business" maxlength="120" required autocomplete="organization">
<label for="f-city">{p.t('المدينة', 'City')}</label><input id="f-city" name="city" maxlength="80" autocomplete="address-level2">
<label for="f-problem">{p.t('إيه أهم مشكلة عايز تحلها؟', 'What is the main problem to solve?')}</label><textarea id="f-problem" name="problem" rows="4" maxlength="600" required aria-describedby="f-note"></textarea>
<p id="f-note" class="muted">{p.t('من غير كلمات سر أو بيانات عملاء أو أرقام مالية.', 'Leave out passwords, customer data and financial figures.')}</p>
<button class="button primary" type="submit">{p.t('افتح الرسالة في واتساب', 'Open the message in WhatsApp')}</button></form>
<noscript><p><a href="{e(d['whatsapp'])}">{p.t('ابعت الطلب على واتساب', 'Send your request on WhatsApp')}</a></p></noscript></section>"""
    return body, p.t("نتائج أعمال بمخرجات وشروط قبول واضحة.", "Business results with clear deliverables and acceptance terms.")


def skills(p: Page, d: dict) -> tuple[str, str]:
    body = p.head("مهارات رفيق", "Rafiq skills", "المهارة ملف تعليمات بيضيف خبرة رفيق لمساعد الذكاء الاصطناعي اللي عندك. التثبيت محتاج كمبيوتر.",
                  "A skill is a set of instructions that adds Rafiq's know-how to the AI agent you already use. Installing one needs a computer.")
    cards = ""
    for s in d["skills"]:
        if s["standalone"]:
            rows = "".join(f'<li><bdi>{AGENTS[k]}</bdi>: {STATUS[v["status"]][p.i]}</li>' for k, v in s["platforms"].items())
            how = f"<ul>{rows}</ul>" + p.code(f"python scripts/rafiq_install.py install {s['id']} --target claude-code")
        else:
            how = f"<p>{p.t('محتاجة المشروع كله: انسخ المستودع وافتحه في مساعدك.', 'Needs the whole project: clone the repository and open it in your agent.')}</p>"
        perms = "".join(f"<li>{e(x)}</li>" for x in s["permissions"])
        cards += (f'<details id="{s["id"]}"><summary><span><b>{p.pick(s["name"])}</b><span>{p.pick(s["outcome"])}</span></span></summary>'
                  f'<p>{p.pick(s["description"])}</p><h3>{p.t("التثبيت", "Install")}</h3>{how}'
                  f'<h3>{p.t("الصلاحيات والبيانات", "Permissions and data")}</h3><div lang="en" dir="ltr"><ul>{perms}</ul><p>{e(s["data_handling"])}</p></div>'
                  f'<p class="muted"><bdi>{s["id"]}</bdi> {s["version"]}</p></details>')
    body += f'<section class="services">{cards}</section>'
    body += f"""<section><h2>{p.t('التثبيت خطوة بخطوة', 'Install, step by step')}</h2><ol class="steps">
<li><p>{p.t('على كمبيوتر عليه Git وPython 3.12، انسخ المستودع.', 'On a computer with Git and Python 3.12, clone the repository.')}</p>{p.code('git clone ' + REPO + '.git rafiq', 'cd rafiq')}</li>
<li><p>{p.t('افحص الجهاز والملفات.', 'Check the computer and the files.')}</p>{p.code('python scripts/rafiq_install.py doctor')}</li>
<li><p>{p.t('ثبّت. الأداة بتعرض كل حاجة هتكتبها وبتستنى موافقتك.', 'Install. The tool shows what it will write and waits for your approval.')}</p>{p.code('python scripts/rafiq_install.py install rafiq-business-xray --target claude-code')}</li></ol>
<p>{p.t('لإزالة المهارة، استخدم uninstall بدل install.', 'To remove a skill, use uninstall instead of install.')}</p></section>
<section><h2>{p.t('كل طريقة معناها إيه؟', 'What each option means')}</h2><dl class="terms">
<dt>{p.t('محادثة جاهزة', 'Prepared conversation')}</dt><dd>{p.t('نص بتنسخه في أي مساعد. مفيش تثبيت.', 'Text you copy into any assistant. Nothing is installed.')}</dd>
<dt>{p.t('مهارة', 'Skill')}</dt><dd>{p.t('ملفات بتتضاف لمساعدك. دي اللي الأداة بتثبتها.', 'Files added to your agent. This is what the installer adds.')}</dd>
<dt>{p.t('إضافة (Plugin)', 'Plugin')}</dt><dd>{p.t('حزمة رفيق جاهزة في المستودع لـ Claude Code وCodex، ومش منشورة في متاجر المزودين لسه.', "A Rafiq package is in the repository for Claude Code and Codex; it is not published in the providers' stores yet.")}</dd>
<dt>MCP</dt><dd>{p.t('ربط للقراءة فقط مع منصة رفيق بتاعتك بعد تشغيلها.', 'A read-only link to your own Rafiq platform once it is running.')}</dd>
<dt>{p.t('المنصة على جهازك', 'Local platform')}</dt><dd>{p.t('اللوحة وتطبيق العميل والموظف، شغالين على كمبيوترك.', 'The dashboard, customer app and staff app, running on your computer.')}</dd>
<dt>{p.t('المنصة على السحابة', 'Cloud platform')}</dt><dd>{p.t('نفس المنصة في حساب استضافة باسمك، بتكلفة من المزود.', 'The same platform in a hosting account you own, billed by the provider.')}</dd></dl>
<p>{p.t('ChatGPT بيدعم رفع المهارات في بعض الخطط، ولسه ما جربناش المسار ده. ولسه ما أكدناش طريقة Cursor الرسمية.', 'ChatGPT accepts skill uploads on some plans; we have not tested that route. We have not confirmed the official method for Cursor.')}</p></section>"""
    return body, p.t("مهارات رفيق وطريقة تثبيتها وصلاحياتها.", "Rafiq skills, how to install them and what they may access.")


def pricing(p: Page, d: dict) -> tuple[str, str]:
    tiers = (("مجاني", "Free", "أشعة الأعمال والمهارات والمنصة على جهازك. ممكن تدفع لمزود الذكاء الاصطناعي اللي بتستخدمه.",
              "The X-Ray, the skills and the platform on your computer. Your AI provider may charge you."),
             ("نتيجة لمرة واحدة", "One-time result", "سعر ثابت بنتفق عليه بعد مراجعة المدخلات وقبل أي شغل.",
              "A fixed price agreed after the inputs are reviewed and before any work."),
             ("خدمة مستمرة", "Ongoing service", "متابعة شهرية بعد ما نتيجة أولى تثبت إنها مفيدة.", "Monthly follow-up, once a first result has proved useful."),
             ("شركات", "Enterprise", "ربط أنظمة وتدريب فرق، بعرض حسب النطاق.", "Integrations and team training, quoted by scope."))
    cards = "".join(f"<article><h2>{p.t(a, b)}</h2><p>{p.t(c, f)}</p></article>" for a, b, c, f in tiers)
    return (p.head("ابدأ مجاناً، وادفع مقابل نتيجة", "Start free, pay for a result", "مش بننشر أسعار لسه. هتعرف السعر كامل قبل ما توافق على أي حاجة.",
                   "We do not publish prices yet. You will know the full price before you agree to anything.")
            + f'<section class="two">{cards}</section><section>{p.button("results", "اطلب نتيجة", "Request a result")}'
            f'<p class="muted">{p.t("مش بنضمن زيادة إيراد أو عائد محدد.", "We do not guarantee revenue or a specific return.")}</p></section>',
            p.t("طريقة تسعير رفيق.", "How Rafiq is priced."))


def try_page(p: Page, d: dict) -> tuple[str, str]:
    body = p.head("جرّب رفيق على نشاطك", "Try Rafiq on your business", "اختار الطريقة اللي تناسبك. لو إنت على الموبايل، ابدأ بالمثال وبعدها كمّل من كمبيوتر.",
                  "Choose what suits you. On a phone, start with the example and continue on a computer.", f'<div class="actions">{p.button("xray", "افتح المثال", "Open the example", "secondary")}</div>')
    cards = ""
    for x in d["platforms"]:
        steps = p.code(*x["steps"]) if x["steps"] else ""
        link = (f'<a class="button primary" href="{e(x["link"])}" data-track="install_clicked" rel="noopener">{p.t("افتح", "Open")} {e(x["name"])}</a>'
                if x.get("link") and x["status"] == "verified" else "")
        cards += (f'<details id="platform-{e(x["id"])}" data-platform="{e(x["id"])}"><summary><span><b>{e(x["name"])}</b>'
                  f'<span>{PLATFORM_STATUS[x["status"]][p.i]}</span></span></summary><p>{e(x["note_" + p.lang])}</p>{steps}{link}</details>')
    body += f"""<section><h2>{p.t('اختار المساعد اللي بتستخدمه', 'Choose the agent you use')}</h2><p class="muted">{p.t('الأزرار بتظهر للطرق اللي اتجربت بس.', 'Buttons appear only for routes we have tested.')}</p><div class="services">{cards}</div></section>
<section><h2>{p.t('حلّل آراء عملائك بس', 'Just analyse your customer feedback')}</h2><p>{p.t('من غير ملف وصف للنشاط: ملف CSV أو Excel أو نص فيه رأي في كل سطر. شغّله من فولدر المهارة.', 'No business brief needed: a CSV, Excel or text file with one opinion per line. Run it from the skill folder.')}</p>{p.code(QUICK.format(name='My Cafe'))}</section>"""
    body += f"""<section><h2>{p.t('مع مساعد ذكاء اصطناعي', 'With an AI agent')}</h2><p>{p.t('ثبّت مهارة الأشعة، وبعدها ابعت الرسالة دي.', 'Install the X-Ray skill, then send this message.')}</p>
<blockquote id="prompt">{e(PROMPT[p.i])}</blockquote><div class="actions"><button class="button primary" type="button" data-copy="prompt" data-done="{p.t('اتنسخت', 'Copied')}">{p.t('انسخ الرسالة', 'Copy the message')}</button>{p.button('skills', 'طريقة التثبيت', 'How to install', 'secondary')}</div></section>
<section><h2>{p.t('من غير مساعد', 'Without an agent')}</h2><p>{p.t('بعد نسخ المستودع، الأمر ده بيعمل تقرير المثال على جهازك. Python لوحده كفاية.', 'After cloning the repository, this command makes the example report on your computer. It needs only Python.')}</p>
{p.code(f'python .agents/skills/rafiq-business-xray/scripts/xray.py --brief examples/business-xray/nile-bean/brief.json --feedback examples/business-xray/nile-bean/feedback.csv --out my-report --language {p.lang}')}
<p>{p.t('لنشاطك إنت، غيّر الملفين حسب', 'For your own business, replace the two files using')} <a href="{REPO}/blob/main/.agents/skills/rafiq-business-xray/references/input-guide.md">{p.t('دليل المدخلات', 'the input guide')}</a>.</p></section>
<section><h2>{p.t('المنصة كاملة', 'The full platform')}</h2><p>{p.t('لوحة المالك وتطبيق العميل وتطبيق الموظف ببيانات تجريبية. محتاجة Python 3.12 وNode 20.', 'The owner dashboard, customer app and staff app with demo data. Needs Python 3.12 and Node 20.')}</p>{p.code('pip install -e ".[dev]"', 'python scripts/demo.py')}</section>"""
    return body, p.t("طرق تجربة رفيق مجاناً.", "Ways to try Rafiq for free.")


def solutions(p: Page, d: dict) -> tuple[str, str]:
    items = (("كافيهات ومطاعم", "Cafés and restaurants", "اعرف إيه بيأخر الطلب، وإيه العملاء بيطلبوه ومش لاقينه.", "See what slows orders, and what customers ask for but cannot find."),
             ("محلات ومتاجر", "Shops and online stores", "اربط الشكاوى بالفرع أو المنتج، وتابع التحسين.", "Link complaints to a branch or product and follow the improvement."),
             ("خدمات وتعليم وعيادات", "Services, education and clinics", "اجمع الرأي بعد الخدمة، من غير بيانات حساسة.", "Collect opinions after the service, without sensitive data."))
    cards = "".join(f"<article><h2>{p.t(a, b)}</h2><p>{p.t(c, f)}</p></article>" for a, b, c, f in items)
    body = p.head("حلول حسب نشاطك", "Solutions for your business", "رفيق بدأ بالكافيهات، وقوائم الكلمات متظبطة عليها. الأنشطة التانية ممكن تحتاج تعديل.",
                  "Rafiq started with cafés, and its word lists are tuned for them. Other businesses may need adjustments.")
    body += f"""<section class="two">{cards}</section><section><h2>{p.t('رحلة التحسين', 'How an improvement happens')}</h2><ol class="steps">
<li>{p.t('نجمع آراء بإذنك.', 'Feedback is collected with your permission.')}</li><li>{p.t('نتأكد من البيانات ونشيل المكرر.', 'Records are checked and repeats removed.')}</li>
<li>{p.t('تشوف المشكلة ودليلها، وتوافق على إجراء.', 'You see the problem and its evidence, and approve an action.')}</li><li>{p.t('الفريق ينفذ، ونقيس قبل وبعد.', 'The team carries it out, and you compare before and after.')}</li></ol>{p.button('results', 'اطلب مساعدة', 'Ask for help')}</section>"""
    return body, p.t("استخدام رفيق في أنواع مختلفة من الأنشطة.", "Using Rafiq in different kinds of business.")


def stories(p: Page, d: dict) -> tuple[str, str]:
    return (p.head("لسه مفيش قصص منشورة", "No stories published yet", "هننشر قصة لما عميل حقيقي يحقق نتيجة متقاسة ويوافق كتابة على نشرها.",
                   "We will publish one when a real customer has a measured result and agrees in writing.",
                   f'<div class="actions">{p.button("xray", "شوف مثال تجريبي", "See a demo example")}</div>'),
            p.t("قصص عملاء رفيق.", "Rafiq customer stories."))


def support(p: Page, d: dict) -> tuple[str, str]:
    body = p.head("الدعم", "Support", "الاستشارة الأولى مجانية. ما تبعتش كلمات سر أو بيانات عملاء.", "The first consultation is free. Do not send passwords or customer data.",
                  f'<div class="actions"><a class="button primary" href="{e(d["whatsapp"])}">{p.t("كلمنا على واتساب", "Message us on WhatsApp")}</a></div>')
    body += f"""<section><h2>{p.t('حلول سريعة', 'Quick fixes')}</h2><dl class="terms"><dt>{p.t('ملف الآراء مش بيفتح', 'The feedback file is refused')}</dt><dd>{p.t('احفظه بصيغة CSV UTF-8، وتأكد إن فيه عمود rating أو text.', 'Save it as CSV UTF-8 and check for a rating or text column.')}</dd>
<dt>{p.t('التقرير بيقول البيانات مش كفاية', 'The report says there is not enough data')}</dt><dd>{p.t('صوت العميل محتاج 10 آراء على الأقل، و30 أحسن.', 'The customer voice needs at least 10 opinions, and 30 is better.')}</dd>
<dt>{p.t('المهارة مش ظاهرة', 'The skill does not appear')}</dt><dd>{p.t('ابدأ جلسة جديدة في مساعدك، وبعدها شغّل doctor.', 'Start a new session in your agent, then run doctor.')}</dd></dl>
<p><a href="{REPO}/issues">{p.t('بلّغ عن مشكلة في GitHub', 'Report a problem on GitHub')}</a>. {p.t('البلاغات هناك ظاهرة للكل.', 'Reports there are public.')}</p></section>"""
    return body, p.t("مساعدة وتواصل.", "Help and contact.")


def workspace(p: Page, d: dict) -> tuple[str, str]:
    body = p.head("مساحة العميل", "Customer workspace", "لسه مفيش دخول من الموقع ده. مساحتك بتشتغل على جهازك أو في حساب استضافة باسمك، وبياناتك بتفضل فيها.",
                  "There is no sign-in on this site yet. Your workspace runs on your computer or in a hosting account you own, and your data stays there.",
                  f'<div class="actions">{p.button("try", "شغّلها على جهازك", "Run it on your computer")}{p.button("results", "اطلب تجهيزها", "Ask us to set it up", "secondary")}</div>')
    body += f"<section><h2>{p.t('جواها إيه', 'What is inside')}</h2>" + p.list(
        ("صندوق آراء العملاء وتحليلها.", "Customer feedback and its analysis."), ("مقارنة بالمنافسين اللي إنت أكدتهم.", "A comparison with competitors you confirmed."),
        ("إجراءات بموافقتك، ومهام للفريق.", "Actions you approve, and tasks for the team."), ("قياس قبل وبعد لكل فرع.", "Before and after measures for each branch.")) + "</section>"
    return body, p.t("مساحة عمل رفيق لنشاطك.", "The Rafiq workspace for your business.")


BUILDERS = {"": home, "xray": xray_page, "products": products, "results": results, "skills": skills, "pricing": pricing,
            "try": try_page, "solutions": solutions, "stories": stories, "support": support, "workspace": workspace}


def build(out: Path) -> list[Path]:
    """Write the site. Only an empty folder, or one this script made, is replaced."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        if not (out / OUT_MARK).is_file():
            raise SystemExit(f"{out} has other files in it. Choose an empty folder.")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / OUT_MARK).write_text("Generated by scripts/build_hub.py\n", encoding="utf-8")
    found = re.search(r"https://wa\.me/\d+", (ROOT / "docs" / "CONTACT.md").read_text(encoding="utf-8"))
    if not found:
        raise SystemExit("docs/CONTACT.md has no WhatsApp link")
    data = {"products": load("RAFIQ_PRODUCTS.json")["products"], "skills": load("RAFIQ_SKILLS.json")["skills"],
            "results": load("RAFIQ_RESULTS.json")["results"], "whatsapp": found.group(),
            "platforms": load("RAFIQ_PLATFORMS.json")["platforms"]}
    written = []
    for lang in ("ar", "en"):
        for slug, builder in BUILDERS.items():
            page = Page(lang, slug)
            folder = out / ("en" if lang == "en" else "") / slug
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(page.shell(*builder(page, data)), encoding="utf-8", newline="\n")
            written.append(folder / "index.html")
    for name in ("hub.css", "hub.js"):
        shutil.copyfile(STATIC / name, out / name)
    shutil.copyfile(ROOT / "docs" / "brand" / "2a-ra-eyes.svg", out / "rafiq.svg")
    if OPTIONS["growth_endpoint"]:
        shutil.copyfile(ROOT / "cfi" / "assets" / "growth" / "rafiq-growth.js", out / "rafiq-growth.js")
    reports = out / "reports"
    reports.mkdir()
    for name in ("nile-bean", "cilantro"):
        brief = json.loads((DEMO / name / "brief.json").read_text(encoding="utf-8"))
        csv_file = DEMO / name / "feedback.csv"
        rows, skipped = xray.read_feedback(csv_file) if csv_file.exists() else ([], None)
        result = xray.analyse(brief, rows, skipped)
        for lang in ("ar", "en"):
            path = reports / f"{name}-{lang}.html"
            path.write_text(xray.render(brief, rows, result, lang), encoding="utf-8", newline="\n")
            written.append(path)
    return written


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the public Rafiq hub.")
    ap.add_argument("--out", type=Path, default=ROOT / "apps" / "hub" / "dist")
    ap.add_argument("--growth-endpoint", help="https://<api>/api/v1 to count page views and install clicks as totals. "
                                              "Only after the privacy review; off by default.")
    args = ap.parse_args()
    if args.growth_endpoint:
        if not args.growth_endpoint.startswith("https://"):
            raise SystemExit("--growth-endpoint must be an https:// URL")
        OPTIONS["growth_endpoint"] = args.growth_endpoint.rstrip("/")
    target = args.out
    print(f"Wrote {len(build(target))} pages to {target}")
