"""Business analyst -> Data Analysis agent coordination (deterministic, no external AI calls).

Inputs: validated feedback only (via analyze_validated_feedback). Outputs: claims with explicit
claim types, evidence IDs and limitations, a plain business summary in the owner's language, and
proposed experiments. Experiments are hypotheses only: baseline, target, owner and window are left
for the owner to set, and nothing is marked verified until a later outcome check.
"""
from sqlalchemy.orm import Session

from cfi.services.analysis import analyze_validated_feedback

CLAIM_TYPES = ("observation", "interpretation", "hypothesis", "correlation", "verified_cause")
SUPPORTED_LANGUAGES = ("en", "ar")

_SUMMARY = {
    "en": {
        "none": "No validated feedback is available yet. Import and validate feedback first.",
        "some": "{n} validated feedback records were analysed. The most frequent words are: {terms}.",
        "no_terms": "{n} validated feedback records were analysed. No frequent words stood out.",
        "limit": "These are word counts, not verified causes. Review the evidence records before acting.",
    },
    "ar": {
        "none": "لا توجد ملاحظات مُتحقَّق منها بعد. استورد الملاحظات وتحقّق منها أولاً.",
        "some": "تم تحليل {n} ملاحظة مُتحقَّق منها. أكثر الكلمات تكراراً: {terms}.",
        "no_terms": "تم تحليل {n} ملاحظة مُتحقَّق منها. لم تظهر كلمات متكررة بارزة.",
        "limit": "هذه أرقام تكرار كلمات، وليست أسباباً مُثبتة. راجع سجلات الأدلة قبل التصرف.",
    },
}


def coordinate_analysis(db: Session, tenant_id: str, language: str) -> dict:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError("unsupported language")
    base = analyze_validated_feedback(db, tenant_id)
    n = base["records_covered"]
    texts = _SUMMARY[language]
    terms = [t["term"] for t in base.get("frequent_terms", [])[:5]]

    if n == 0:
        summary = texts["none"]
    elif terms:
        summary = texts["some"].format(n=n, terms=", ".join(terms)) + " " + texts["limit"]
    else:
        summary = texts["no_terms"].format(n=n) + " " + texts["limit"]

    evidence = base.get("evidence_ids", [])
    claims = []
    if n:
        claims.append({"type": "observation", "text": f"{n} validated records",
                       "evidence_ids": evidence})
        for item in base.get("frequent_terms", [])[:5]:
            claims.append({"type": "observation", "text": f"term '{item['term']}' appears {item['count']} times",
                           "evidence_ids": evidence})
        # Any reading of the terms is a hypothesis, never a cause.
        if terms:
            claims.append({"type": "hypothesis", "text": f"customers may be talking about: {', '.join(terms)}",
                           "evidence_ids": evidence, "confidence": "low"})

    experiments = []
    for term in terms[:3]:
        experiments.append({
            "hypothesis": f"Addressing '{term}' feedback may improve ratings",
            "claim_type": "hypothesis",
            "baseline": None,      # owner sets
            "target": None,        # owner sets
            "owner": None,         # owner sets
            "window_days": None,   # owner sets
            "requires_owner_approval": True,
        })

    return {
        "language": language,
        "records_covered": n,
        "summary": summary,
        "claims": claims,
        "proposed_experiments": experiments,
        "limitations": base.get("limitations", []),
        "external_processing": False,
    }
