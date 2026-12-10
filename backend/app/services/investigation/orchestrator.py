"""Persisted 5-agent investigation orchestrator."""

import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.domain import InvestigationRecord, MatchRecord, ReportRecord
from app.repositories.base import RepositoryRegistry
from app.services.ai.service import AIService
from app.services.investigation.agents import (
    EvidenceAnalystAgent,
    EvidenceExplainerAgent,
    MatchingDetectiveAgent,
    SemanticSearchSpecialistAgent,
    VerificationGuardianAgent,
)
from app.services.notifications.notification_service import NotificationService


class InvestigationOrchestrator:
    """Executes and persists the bounded 5-agent investigation workflow."""

    def __init__(
        self,
        *,
        repos: RepositoryRegistry,
        ai_service: AIService,
        notifications: NotificationService,
        settings: Settings,
    ) -> None:
        self._repos = repos
        self._ai = ai_service
        self._notifications = notifications
        self._settings = settings

        self._analyst = EvidenceAnalystAgent(ai_service, repos.media)
        self._searcher = SemanticSearchSpecialistAgent(ai_service, repos.reports)
        self._detective = MatchingDetectiveAgent(settings)
        self._explainer = EvidenceExplainerAgent()
        self._guardian = VerificationGuardianAgent(repos.claims)

    async def run_investigation(
        self,
        *,
        report_id: str,
        max_candidates: int | None = None,
    ) -> tuple[InvestigationRecord, list[MatchRecord]]:
        source = await self._repos.reports.get(report_id)
        if source is None:
            raise NotFoundError("Target report for investigation was not found.")

        started_at = datetime.now(UTC)
        inv_id = f"inv_{uuid.uuid4().hex[:16]}"
        investigation = InvestigationRecord(
            id=inv_id,
            owner_session_id=source.owner_session_id,
            demo_session_id=source.demo_session_id,
            source_report_id=source.id,
            source_report_type=source.report_type,
            status="running",
            analysis_mode=source.analysis_mode,
            started_at=started_at,
        )
        await self._repos.investigations.create(investigation)

        await self._repos.reports.update(
            source.model_copy(
                update={
                    "status": "investigating" if source.status == "open" else source.status,
                    "latest_investigation_id": inv_id,
                    "updated_at": started_at,
                }
            )
        )

        steps = []
        try:
            # 1. Agent 1 — Evidence Analyst
            source, step1 = await self._analyst.run(source)
            steps.append(step1)

            # 2. Agent 2 — Semantic Search Specialist
            bound = min(
                max_candidates or self._settings.max_candidates_to_retrieve,
                self._settings.max_candidates_to_retrieve,
            )
            source_emb, candidates, cand_embeddings, step2 = await self._searcher.run(source, max_candidates=bound)
            steps.append(step2)

            # Persist updated source embedding reference + candidate embedding ids
            source = source.model_copy(update={"embedding_id": source_emb.id, "updated_at": datetime.now(UTC)})
            await self._repos.reports.update(source)
            for cand in candidates:
                if cand.id in cand_embeddings and cand.embedding_id != cand_embeddings[cand.id].id:
                    await self._repos.reports.update(
                        cand.model_copy(update={"embedding_id": cand_embeddings[cand.id].id})
                    )

            # 3. Agent 3 — Matching Detective
            scored, step3 = await self._detective.run(
                source=source,
                source_embedding=source_emb,
                candidates=candidates,
                candidate_embeddings=cand_embeddings,
            )
            steps.append(step3)

            # 4. Agent 4 — Evidence Explainer
            matches, step4 = await self._explainer.run(
                source=source,
                scored_candidates=scored,
                investigation_id=inv_id,
            )
            steps.append(step4)

            persisted_matches: list[MatchRecord] = []
            for m in matches:
                saved = await self._repos.matches.upsert(m)
                persisted_matches.append(saved)

            # 5. Agent 5 — Verification Guardian
            candidates_by_id: dict[str, ReportRecord] = {c.id: c for c in candidates}
            step5 = await self._guardian.run(
                source=source,
                matches=persisted_matches,
                candidates_by_id=candidates_by_id,
            )
            steps.append(step5)

            completed_at = datetime.now(UTC)
            duration_ms = round((completed_at - started_at).total_seconds() * 1000.0, 2)

            viable_matches = [m for m in persisted_matches if m.overall_score >= 0.45]
            if source.status in ("open", "investigating"):
                new_status = "matched" if viable_matches else "open"
                source = await self._repos.reports.update(
                    source.model_copy(
                        update={
                            "status": new_status,
                            "latest_investigation_id": inv_id,
                            "updated_at": completed_at,
                        }
                    )
                )

            for m in viable_matches:
                # Notify the opposite owner when a viable match is discovered across sessions
                other_session = (
                    m.found_owner_session_id
                    if source.owner_session_id == m.lost_owner_session_id
                    else m.lost_owner_session_id
                )
                if other_session != source.owner_session_id:
                    await self._notifications.notify(
                        session_id=other_session,
                        title="Potential match discovered",
                        message=(
                            f"An investigation for '{source.title}' found a candidate match "
                            f"({round(m.overall_score * 100)}% similarity indicator)."
                        ),
                        kind="match_found",
                        related_id=m.id,
                    )

            if viable_matches:
                await self._notifications.notify(
                    session_id=source.owner_session_id,
                    title="Investigation found candidate matches",
                    message=(f"{len(viable_matches)} viable candidate(s) discovered for '{source.title}'."),
                    kind="match_found",
                    related_id=viable_matches[0].id,
                )

            await self._notifications.record_audit(
                session_id=source.owner_session_id,
                event_type="investigation_completed",
                summary=(
                    f"Investigation {inv_id} scanned {len(candidates)} candidate(s) and recorded "
                    f"{len(persisted_matches)} match(es)."
                ),
                entity_type="investigation",
                entity_id=inv_id,
                metadata={
                    "report_id": source.id,
                    "matches_found": len(persisted_matches),
                    "analysis_mode": source.analysis_mode,
                },
            )

            completed = investigation.model_copy(
                update={
                    "status": "completed",
                    "analysis_mode": source.analysis_mode,
                    "total_candidates_scanned": len(candidates),
                    "matches_found": len(persisted_matches),
                    "steps": steps,
                    "match_ids": [m.id for m in persisted_matches],
                    "completed_at": completed_at,
                    "duration_ms": duration_ms,
                }
            )
            await self._repos.investigations.update(completed)
            return completed, persisted_matches
        except Exception as exc:
            completed_at = datetime.now(UTC)
            failed = investigation.model_copy(
                update={
                    "status": "failed",
                    "steps": steps,
                    "completed_at": completed_at,
                    "duration_ms": round((completed_at - started_at).total_seconds() * 1000.0, 2),
                    "error_message": type(exc).__name__,
                }
            )
            await self._repos.investigations.update(failed)
            raise
