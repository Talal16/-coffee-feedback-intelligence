"""Deterministic baseline analysis over validated data; LLM providers are optional adapters."""
from collections import Counter
from sqlalchemy.orm import Session
from cfi.db.models import Feedback


def analyze_validated_feedback(db: Session, tenant_id: str) -> dict:
    rows = db.query(Feedback).filter_by(tenant_id=tenant_id, quality_status="validated").all()
    if not rows:
        return {"records_covered": 0, "summary": "No validated feedback available",
                "rating_distribution": {}, "themes": [], "evidence_ids": []}
    ratings = Counter(str(r.rating) for r in rows if r.rating is not None)
    # This baseline deliberately avoids pretending keyword counts are semantic AI classification.
    terms = Counter()
    for row in rows:
        for token in row.text.lower().split():
            token = "".join(ch for ch in token if ch.isalpha())
            if len(token) >= 4:
                terms[token] += 1
    top_terms = [{"term": term, "count": count} for term, count in terms.most_common(10)]
    return {"records_covered": len(rows), "summary": "Deterministic baseline; not AI sentiment analysis",
            "rating_distribution": dict(ratings), "frequent_terms": top_terms,
            "evidence_ids": [r.id for r in rows[:100]],
            "limitations": ["Only validated records are included",
                            "Frequent terms are not semantic themes or causal explanations"]}
