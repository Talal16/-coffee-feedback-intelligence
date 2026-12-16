"""What an opinion talks about and whether it is praise or a complaint. Fixed Arabic and English word lists.

Deterministic and local: text is matched, never executed, sent to a model or treated as an instruction. Simple word
matching misses sarcasm and unusual wording, so results are always shown with sample counts and as public opinion.
A trailing * in a word list allows endings (slow* matches slowly).
"""
import re
import unicodedata

# key: (Arabic label, English label, neutral words, praise words, complaint words)
TOPICS = {
    "speed": ("سرعة الخدمة", "Speed of service",
              "queue* wait* minutes انتظار* استني* طابور* دقيقه دقايق دقائق",
              "fast faster quick quickly سريع* سرعه اسرع", "slow* late delay* forever بطي* تاخر* اتاخر* متاخر* تاخير*"),
    "staff": ("معاملة الموظفين", "Staff and welcome",
              "staff service waiter* barista* cashier* employee* موظف* خدمه معامله* باريستا كاشير* ويتر*",
              "friendly helpful polite welcoming بشوش* محترم* ودود* متعاون*", "rude ignored unhelpful وقح* متكبر*"),
    "quality": ("جودة المنتج", "Product quality",
                "coffee latte espresso cappuccino food drink* dessert* cake* taste* قهوه لاتيه اكل مشروب* طعم* حلويات",
                "delicious tasty لذيذ* طعمه_حلو", "burnt stale bland tasteless محروق* بايت*"),
    "price": ("السعر والقيمة", "Price and value", "price* cost* value سعر* اسعار* تمن*",
              "cheap affordable reasonable رخيص* معقول*", "expensive overpriced pricey غالي* غاليه مبالغ*"),
    "cleanliness": ("النظافة", "Cleanliness", "toilet* bathroom* hygiene حمام* نظافه",
                    "clean spotless نظيف*", "dirty filthy وسخ* قذر*"),
    "comfort": ("راحة المكان", "Comfort and atmosphere",
                "seating seat* chair* atmosphere music place* ambience قعده كراسي تكييف* مكان جو",
                "cozy quiet calm comfortable هادي* مريح*", "noisy crowded hot cramped دوشه حر ضيق*"),
    "wifi": ("الإنترنت والشغل", "Wi-Fi and working", "wifi wi-fi internet socket* outlet* واي_فاي النت انترنت فيش*",
             "", "drops dropping disconnect* بيفصل* بيقطع*"),
    "parking": ("الركن والوصول", "Parking and access", "parking ركن* باركينج جراج", "", ""),
    "delivery": ("التوصيل", "Delivery", "delivery دليفري توصيل*", "", ""),
    "variety": ("تنوع المنيو", "Menu variety", "menu options choices variety منيو اختيارات تنوع", "varied متنوع*", "limited محدود*"),
}
POSITIVE = ("good great best excellent amazing love* lovely perfect nice beautiful strong wonderful improved better free "
            "حلو* جميل* ممتاز* رائع* احسن افضل تحفه جامد* كويس* ظريف* لطيف* مجاني* شكرا برافو عجب*")
NEGATIVE = ("bad worst awful terrible poor horrible weak broken disappointing disappointed long never problem* "
            "وحش* سيء* سيئ* زفت ضعيف* طويل* مشكله مشاكل اسوا ردي* محبط* فظيع*")
NEGATIONS = {"not", "no", "never", "without", "isn't", "wasn't", "aren't", "don't", "didn't", "isnt", "wasnt",
             "مش", "مو", "ليس", "ليست", "بدون", "غير", "ماكانش", "مكانش", "مفيش", "مافيش"}
_AR = re.compile(r"[؀-ۿ]")
_SPLIT = re.compile(r"[.,!?؟،؛;:\n]+|\b(?:but|however|though|although|otherwise|بس|لكن|ولكن)\b")
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": "", "’": "'"})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().translate(_MAP)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _pattern(words: str) -> re.Pattern | None:
    parts = []
    for word in normalize(words).split():
        stem, ending = (word[:-1], r"\w*") if word.endswith("*") else (word, "")
        stem = re.escape(stem).replace("_", r"\s")
        parts.append((r"(?:[وفبلك]?(?:ال)?|لل)" if _AR.search(stem) else "") + stem + ending)
    return re.compile(rf"(?<!\w)(?:{'|'.join(parts)})(?!\w)") if parts else None


_COMPILED = {k: tuple(_pattern(w) for w in v[2:]) for k, v in TOPICS.items()}
_POSITIVE, _NEGATIVE = _pattern(POSITIVE), _pattern(NEGATIVE)


def _score(clause: str, pattern: re.Pattern | None, sign: int) -> int:
    """Count matches, flipping one that follows a negation within two words ('not good', 'مش غالي')."""
    total = 0
    for match in pattern.finditer(clause) if pattern else ():
        before = clause[:match.start()].split()[-2:]
        total += -sign if NEGATIONS.intersection(before) else sign
    return total


def topics_in(text: str) -> set[str]:
    clean = normalize(text)
    return {k for k, patterns in _COMPILED.items() if any(p and p.search(clean) for p in patterns)}


def classify(text: str, rating: int | None) -> dict[str, int]:
    """Topic -> 1 (praise) or -1 (complaint). Unclear mentions are left out, never guessed."""
    fallback = 0 if rating is None or rating == 3 else (1 if rating > 3 else -1)
    totals: dict[str, int] = {}
    for clause in _SPLIT.split(normalize(text)):
        general = _score(clause, _POSITIVE, 1) + _score(clause, _NEGATIVE, -1)
        own = {k: _score(clause, p[1], 1) + _score(clause, p[2], -1) for k, p in _COMPILED.items()}
        mentioned = [k for k, p in _COMPILED.items() if own[k] or any(x and x.search(clause) for x in p)]
        # The star rating speaks for a topic only when the clause is about that one topic and says nothing else.
        rating_sign = fallback if len(mentioned) == 1 else 0
        for key in mentioned:
            value = own[key] or general or rating_sign
            totals[key] = totals.get(key, 0) + (value > 0) - (value < 0)
    return {k: 1 if v > 0 else -1 for k, v in totals.items() if v}
