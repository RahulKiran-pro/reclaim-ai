"""Grounded natural-language match explanations strictly reflecting computed evidence."""

from app.models.domain import ReportRecord
from app.schemas.api import AnalysisMode
from app.services.matching.scorer import MatchEvaluationResult


def build_grounded_explanation(
    *,
    lost: ReportRecord,
    found: ReportRecord,
    evaluation: MatchEvaluationResult,
) -> tuple[str, str, AnalysisMode]:
    """Generate an evidence-grounded explanation and recommended next action without modifying scores."""
    item_label = (found.category or lost.category or "item").replace("_", " ")
    score_pct = round(evaluation.overall_score * 100)

    has_strong_contradiction = any(c.severity == "strong" for c in evaluation.contradictory_evidence)
    if has_strong_contradiction:
        strength = "an unlikely match due to conflicting evidence"
    elif evaluation.overall_score >= 0.72 and evaluation.evidence_coverage >= 0.55:
        strength = "a strong potential match"
    elif evaluation.overall_score >= 0.48:
        strength = "a moderate potential match"
    else:
        strength = "a weak or uncertain candidate"

    lead = (
        f"This {item_label} is {strength} ({score_pct}% similarity indicator, "
        f"{evaluation.evidence_coverage:.0%} evidence coverage)."
    )

    parts = [lead]
    if evaluation.supporting_evidence:
        parts.append("Supporting signals: " + " ".join(evaluation.supporting_evidence[:3]))
    if evaluation.contradictory_evidence:
        con_texts = [c.description for c in evaluation.contradictory_evidence[:2]]
        parts.append("Contradictions detected: " + " ".join(con_texts))
    if evaluation.missing_information:
        parts.append("Uncertainties: " + evaluation.missing_information[0])

    parts.append("Ownership must still be verified via confidential verification before recovery.")

    if has_strong_contradiction or evaluation.overall_score < 0.35:
        recommended_action = (
            "Review contradictions carefully before dismissing; do not initiate claim "
            "unless key discrepancies are explained."
        )
    elif found.verification_questions:
        recommended_action = (
            "Inspect side-by-side evidence and submit an ownership claim answering "
            "the finder's undisclosed verification question."
        )
    else:
        recommended_action = (
            "Inspect side-by-side evidence and provide additional distinguishing details to verify ownership."
        )

    return " ".join(parts), recommended_action, "deterministic_fallback"
