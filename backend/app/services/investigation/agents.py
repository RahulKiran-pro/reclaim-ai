"""Modular investigation agents executing deterministic and AI-assisted responsibilities."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import Settings
from app.models.domain import EmbeddingRecord, MatchRecord, ReportRecord
from app.repositories.base import (
    ClaimRepository,
    MediaRepository,
    ReportRepository,
)
from app.schemas.api import AgentStepTrace
from app.services.ai.base import ImagePayload
from app.services.ai.service import AIService
from app.services.matching.explainer import build_grounded_explanation
from app.services.matching.scorer import MatchEvaluationResult, evaluate_match


@dataclass
class ScoredCandidate:
    candidate: ReportRecord
    evaluation: MatchEvaluationResult


def _make_trace(
    *,
    agent_name: str,
    role: str,
    started_at: datetime,
    status: str,
    summary: str,
    details: dict,
) -> AgentStepTrace:
    completed_at = datetime.now(UTC)
    duration_ms = max(0.0, round((completed_at - started_at).total_seconds() * 1000.0, 2))
    return AgentStepTrace(
        agent_name=agent_name,
        role=role,
        status=status,  # type: ignore[arg-type]
        started_at=started_at,
        completed_at=completed_at,
        duration_ms=duration_ms,
        summary=summary,
        details=details,
    )


class EvidenceAnalystAgent:
    """Agent 1: Validates report attributes, runs multimodal extraction if needed, and logs gaps."""

    def __init__(self, ai_service: AIService, media_repo: MediaRepository) -> None:
        self._ai = ai_service
        self._media = media_repo

    async def run(self, report: ReportRecord) -> tuple[ReportRecord, AgentStepTrace]:
        started = datetime.now(UTC)
        updated = report
        if updated.extracted_evidence is None:
            images: list[ImagePayload] = []
            for mid in updated.media_ids:
                media = await self._media.get(mid)
                if media is not None:
                    import base64

                    images.append(
                        ImagePayload(
                            content=base64.b64decode(media.content_b64),
                            content_type=media.content_type,
                            sha256=media.sha256,
                        )
                    )
            analysis = await self._ai.analyze_evidence(
                title=updated.title,
                description=updated.description,
                category_hint=updated.category,
                images=images,
            )
            ev = analysis.evidence
            updated = updated.model_copy(
                update={
                    "extracted_evidence": ev,
                    "analysis_mode": analysis.analysis_mode,
                    "brand": updated.brand or ev.brand,
                    "primary_color": updated.primary_color or ev.primary_color,
                    "material": updated.material or ev.material,
                    "shape": updated.shape or ev.shape,
                    "condition": updated.condition or ev.condition,
                    "distinctive_features": updated.distinctive_features or ev.distinctive_features,
                    "visible_markings": updated.visible_markings or ev.visible_markings,
                }
            )

        ev = updated.extracted_evidence
        uncertain = ev.uncertain_attributes if ev else []
        trace = _make_trace(
            agent_name="Evidence Analyst",
            role="Multimodal attribute validation and gap detection",
            started_at=started,
            status="completed" if not uncertain else "warning",
            summary=(
                f"Normalized evidence for '{updated.title}' ({updated.category}) "
                f"via {updated.analysis_mode}; {len(uncertain)} uncertain attribute(s)."
            ),
            details={
                "category": updated.category,
                "analysis_mode": updated.analysis_mode,
                "uncertain_attributes": uncertain,
                "media_count": len(updated.media_ids),
            },
        )
        return updated, trace


class SemanticSearchSpecialistAgent:
    """Agent 2: Generates/retrieves cached embeddings and retrieves bounded opposite-type candidates."""

    def __init__(self, ai_service: AIService, report_repo: ReportRepository) -> None:
        self._ai = ai_service
        self._reports = report_repo

    async def run(
        self,
        source: ReportRecord,
        *,
        max_candidates: int,
    ) -> tuple[
        EmbeddingRecord,
        list[ReportRecord],
        dict[str, EmbeddingRecord],
        AgentStepTrace,
    ]:
        started = datetime.now(UTC)
        source_emb = await self._ai.get_or_create_report_embedding(source)
        target_type = "found" if source.report_type == "lost" else "lost"
        candidates = await self._reports.list_candidates(
            target_type=target_type,
            demo_session_id=source.demo_session_id,
            category=source.category,
            limit=max_candidates,
        )
        # Filter out exact same report id just in case
        candidates = [c for c in candidates if c.id != source.id]

        sem = asyncio.Semaphore(4)

        async def _embed_candidate(cand: ReportRecord) -> tuple[str, EmbeddingRecord]:
            async with sem:
                emb = await self._ai.get_or_create_report_embedding(cand)
                return cand.id, emb

        emb_pairs = await asyncio.gather(*(_embed_candidate(c) for c in candidates))
        cand_embeddings = dict(emb_pairs)

        trace = _make_trace(
            agent_name="Semantic Search Specialist",
            role="Embedding retrieval and bounded candidate filtering",
            started_at=started,
            status="completed",
            summary=(
                f"Retrieved {len(candidates)} bounded '{target_type}' candidate(s) "
                f"using {source_emb.embedding_mode} embeddings ({source_emb.dimensions}d)."
            ),
            details={
                "target_type": target_type,
                "candidates_retrieved": len(candidates),
                "embedding_mode": source_emb.embedding_mode,
                "embedding_dimensions": source_emb.dimensions,
            },
        )
        return source_emb, candidates, cand_embeddings, trace


class MatchingDetectiveAgent:
    """Agent 3: Computes deterministic hybrid scores, detects contradictions, and ranks candidates."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def run(
        self,
        *,
        source: ReportRecord,
        source_embedding: EmbeddingRecord,
        candidates: list[ReportRecord],
        candidate_embeddings: dict[str, EmbeddingRecord],
    ) -> tuple[list[ScoredCandidate], AgentStepTrace]:
        started = datetime.now(UTC)
        scored: list[ScoredCandidate] = []
        contradictions_total = 0

        for cand in candidates:
            cand_emb = candidate_embeddings.get(cand.id)
            if source.report_type == "lost":
                lost_r, found_r = source, cand
                lost_vec = source_embedding.vector
                found_vec = cand_emb.vector if cand_emb else None
                lost_model = source_embedding.model_identifier
                found_model = cand_emb.model_identifier if cand_emb else None
            else:
                lost_r, found_r = cand, source
                lost_vec = cand_emb.vector if cand_emb else None
                found_vec = source_embedding.vector
                lost_model = cand_emb.model_identifier if cand_emb else None
                found_model = source_embedding.model_identifier

            evaluation = evaluate_match(
                lost=lost_r,
                found=found_r,
                lost_embedding=lost_vec,
                found_embedding=found_vec,
                settings=self._settings,
                lost_embedding_model=lost_model,
                found_embedding_model=found_model,
            )
            contradictions_total += len(evaluation.contradictory_evidence)
            if (
                evaluation.overall_score >= self._settings.min_match_score_threshold
                or evaluation.contradictory_evidence
            ):
                scored.append(ScoredCandidate(candidate=cand, evaluation=evaluation))

        scored.sort(key=lambda item: item.evaluation.overall_score, reverse=True)
        top_score = scored[0].evaluation.overall_score if scored else 0.0

        trace = _make_trace(
            agent_name="Matching Detective",
            role="Hybrid evidence scoring and contradiction detection",
            started_at=started,
            status="completed",
            summary=(
                f"Evaluated {len(candidates)} candidate(s); retained {len(scored)} ranked match(es) "
                f"(top similarity {top_score:.0%}, {contradictions_total} contradiction signal(s))."
            ),
            details={
                "candidates_evaluated": len(candidates),
                "retained_matches": len(scored),
                "top_score": top_score,
                "contradictions_detected": contradictions_total,
            },
        )
        return scored, trace


class EvidenceExplainerAgent:
    """Agent 4: Produces evidence-grounded explanations and next actions."""

    async def run(
        self,
        *,
        source: ReportRecord,
        scored_candidates: list[ScoredCandidate],
        investigation_id: str,
    ) -> tuple[list[MatchRecord], AgentStepTrace]:
        started = datetime.now(UTC)
        matches: list[MatchRecord] = []

        for item in scored_candidates:
            cand = item.candidate
            ev = item.evaluation
            if source.report_type == "lost":
                lost_r, found_r = source, cand
            else:
                lost_r, found_r = cand, source

            explanation, action, mode = build_grounded_explanation(
                lost=lost_r,
                found=found_r,
                evaluation=ev,
            )
            matches.append(
                MatchRecord(
                    id=f"match_{lost_r.id}_{found_r.id}",
                    demo_session_id=source.demo_session_id,
                    investigation_id=investigation_id,
                    lost_report_id=lost_r.id,
                    found_report_id=found_r.id,
                    lost_owner_session_id=lost_r.owner_session_id,
                    found_owner_session_id=found_r.owner_session_id,
                    overall_score=ev.overall_score,
                    evidence_coverage=ev.evidence_coverage,
                    semantic_score=ev.semantic_score,
                    visual_score=ev.visual_score,
                    geographical_score=ev.geographical_score,
                    temporal_score=ev.temporal_score,
                    distinctive_score=ev.distinctive_score,
                    distance_km=ev.distance_km,
                    components=ev.components,
                    supporting_evidence=ev.supporting_evidence,
                    contradictory_evidence=ev.contradictory_evidence,
                    missing_information=ev.missing_information,
                    explanation=explanation,
                    explanation_mode=mode,
                    recommended_action=action,
                )
            )

        trace = _make_trace(
            agent_name="Evidence Explainer",
            role="Grounded rationale and uncertainty synthesis",
            started_at=started,
            status="completed",
            summary=f"Generated evidence-grounded explanations for {len(matches)} match record(s).",
            details={"explanations_generated": len(matches)},
        )
        return matches, trace


class VerificationGuardianAgent:
    """Agent 5: Audits verification readiness and claim safety across ranked candidates."""

    def __init__(self, claim_repo: ClaimRepository) -> None:
        self._claims = claim_repo

    async def run(
        self,
        *,
        source: ReportRecord,
        matches: list[MatchRecord],
        candidates_by_id: dict[str, ReportRecord],
    ) -> AgentStepTrace:
        started = datetime.now(UTC)
        ready_count = 0
        missing_q_count = 0
        active_claim_count = 0

        for m in matches:
            found_r = candidates_by_id.get(m.found_report_id) or (source if source.report_type == "found" else None)
            if found_r and found_r.verification_questions:
                ready_count += 1
            else:
                missing_q_count += 1
            existing = await self._claims.find_active_claim(
                claimant_session_id=m.lost_owner_session_id,
                found_report_id=m.found_report_id,
            )
            if existing is not None:
                active_claim_count += 1

        trace = _make_trace(
            agent_name="Verification Guardian",
            role="Ownership verification readiness and safety enforcement",
            started_at=started,
            status="completed" if missing_q_count == 0 else "warning",
            summary=(
                f"Audited {len(matches)} match(es): {ready_count} protected by undisclosed verification question(s), "
                f"{active_claim_count} active claim(s)."
            ),
            details={
                "verification_protected": ready_count,
                "missing_verification_questions": missing_q_count,
                "active_claims": active_claim_count,
            },
        )
        return trace
