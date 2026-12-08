"""Closed-loop check for an improvement action: did the recorded outcome reach the target?

Judged only from the owner's measured baseline, target, direction and recorded outcome.
The result is always a correlation with the action unless a controlled comparison is recorded,
so the claim type is fixed to 'correlation'. Never reported as a verified cause here.
"""
from cfi.db.models import Issue


def verify_outcome(issue: Issue) -> dict:
    base = {"claim_type": "correlation", "issue_id": issue.id}
    if issue.baseline_value is None or issue.target_value is None or issue.metric_direction not in ("higher", "lower"):
        return {**base, "status": "not_measurable",
                "note": "Set a baseline, a target and a direction (higher or lower) to verify."}
    if issue.outcome_value is None:
        return {**base, "status": "awaiting_outcome", "note": "No outcome recorded yet."}

    higher = issue.metric_direction == "higher"
    improved = (issue.outcome_value > issue.baseline_value) if higher else (issue.outcome_value < issue.baseline_value)
    target_met = (issue.outcome_value >= issue.target_value) if higher else (issue.outcome_value <= issue.target_value)
    if target_met:
        status = "target_met"
    elif improved:
        status = "improved_target_not_met"
    elif issue.outcome_value == issue.baseline_value:
        status = "no_change"
    else:
        status = "worse"
    return {**base, "status": status, "baseline": issue.baseline_value, "target": issue.target_value,
            "outcome": issue.outcome_value,
            "note": "Recorded change only; this is a correlation with the action, not a proven cause."}
