"""Deterministic baseline analysis over validated data; LLM providers are optional adapters."""
from collections import Counter

from sqlalchemy.orm import Session

from cfi.db.models import Feedback


def analyze_validated_feedback(db: Session, tenant_id: str) -> dict:
    rows = (
        db.query(Feedback)
        .filter_by(tenant_id=tenant_id, quality_status="validated")
        .yield_per(1000)
    )
    ratings = Counter()
    terms = Counter()
    evidence_ids = []
    records_covered = 0

    # Stream database rows so large tenants do not require loading every feedback
    # object into memory. The output evidence sample remains bounded.
    for row in rows:
        records_covered += 1
        if row.rating is not None:
            ratings[str(row.rating)] += 1
        if len(evidence_ids) < 100:
            evidence_ids.append(row.id)
        # Provenance labels remain visible on feedback records but are not customer language.
        analysis_text = row.text.replace("[SYNTHETIC DEMO]", "")
        for token in analysis_text.lower().split():
            token = "".join(ch for ch in token if ch.isalpha())
            if len(token) >= 4:
                terms[token] += 1

    if records_covered == 0:
        return {
            "records_covered": 0,
            "summary": "No validated feedback available",
            "rating_distribution": {},
            "themes": [],
            "evidence_ids": [],
        }

    top_terms = [{"term": term, "count": count} for term, count in terms.most_common(10)]
    return {
        "records_covered": records_covered,
        "summary": "Deterministic baseline; not AI sentiment analysis",
        "rating_distribution": dict(ratings),
        "frequent_terms": top_terms,
        "evidence_ids": evidence_ids,
        "limitations": [
            "Only validated records are included",
            "Frequent terms are not semantic themes or causal explanations",
            "Evidence list is a bounded sample of at most 100 records",
        ],
    }
