"""Cached AI service wrapper avoiding redundant calls via input-hash + model-identifier keys."""

import hashlib
import uuid

from app.core.config import Settings
from app.models.domain import EmbeddingRecord, EvidenceCacheRecord, ReportRecord
from app.repositories.base import EmbeddingRepository, EvidenceCacheRepository
from app.schemas.api import EvidenceAnalysisResult
from app.services.ai.base import AIProvider, DetectiveOutput, ImagePayload


class AIService:
    """Facade coordinating AIProvider calls with persistent evidence and embedding caches."""

    def __init__(
        self,
        *,
        provider: AIProvider,
        evidence_cache: EvidenceCacheRepository,
        embeddings: EmbeddingRepository,
        settings: Settings,
    ) -> None:
        self._provider = provider
        self._evidence_cache = evidence_cache
        self._embeddings = embeddings
        self._settings = settings

    def _active_extraction_model(self) -> str:
        if self._settings.is_gemini_configured:
            return self._settings.gemini_model
        return "deterministic-fallback-v1"

    def _active_embedding_model(self) -> str:
        if self._settings.is_gemini_configured:
            return self._settings.gemini_embedding_model
        return "deterministic-hash-256d-v1"

    @staticmethod
    def build_evidence_cache_key(
        *,
        title: str,
        description: str,
        category_hint: str | None,
        images: list[ImagePayload],
        model_id: str,
    ) -> str:
        h = hashlib.sha256()
        h.update(model_id.encode("utf-8"))
        h.update(b"|")
        h.update((title or "").strip().lower().encode("utf-8"))
        h.update(b"|")
        h.update((description or "").strip().lower().encode("utf-8"))
        h.update(b"|")
        h.update((category_hint or "").strip().lower().encode("utf-8"))
        for img in images:
            h.update(b"|")
            h.update(img.sha256.encode("utf-8"))
        return f"ev_{h.hexdigest()[:40]}"

    @staticmethod
    def build_embedding_cache_key(*, text: str, model_id: str) -> str:
        h = hashlib.sha256()
        h.update(model_id.encode("utf-8"))
        h.update(b"|")
        h.update(text.strip().lower().encode("utf-8"))
        return f"emb_{h.hexdigest()[:40]}"

    async def analyze_evidence(
        self,
        *,
        title: str,
        description: str,
        category_hint: str | None,
        images: list[ImagePayload],
    ) -> EvidenceAnalysisResult:
        model_id = self._active_extraction_model()
        cache_key = self.build_evidence_cache_key(
            title=title,
            description=description,
            category_hint=category_hint,
            images=images,
            model_id=model_id,
        )
        cached = await self._evidence_cache.get(cache_key)
        if cached is not None:
            return EvidenceAnalysisResult(
                evidence=cached.evidence,
                suggested_title=cached.suggested_title,
                suggested_description=cached.suggested_description,
                analysis_mode=cached.analysis_mode,
                provider_status=("live_gemini" if cached.analysis_mode == "gemini_live" else "deterministic_fallback"),
                model_identifier=cached.model_identifier,
                cached=True,
                input_hash=cache_key,
            )

        raw = await self._provider.extract_evidence(
            title=title,
            description=description,
            category_hint=category_hint,
            images=images,
        )
        # Only cache under the actual model_identifier when inference succeeded in its primary mode,
        # or cache deterministic fallback under its own key so subsequent configured runs aren't shadowed.
        actual_key = self.build_evidence_cache_key(
            title=title,
            description=description,
            category_hint=category_hint,
            images=images,
            model_id=raw.model_identifier,
        )
        await self._evidence_cache.set(
            EvidenceCacheRecord(
                cache_key=actual_key,
                model_identifier=raw.model_identifier,
                analysis_mode=raw.analysis_mode,
                evidence=raw.evidence,
                suggested_title=raw.suggested_title,
                suggested_description=raw.suggested_description,
            )
        )
        return EvidenceAnalysisResult(
            evidence=raw.evidence,
            suggested_title=raw.suggested_title,
            suggested_description=raw.suggested_description,
            analysis_mode=raw.analysis_mode,
            provider_status=raw.provider_status,
            model_identifier=raw.model_identifier,
            cached=False,
            provider_warning=raw.provider_warning,
            input_hash=actual_key,
        )

    @staticmethod
    def build_report_embedding_text(report: ReportRecord) -> str:
        """Build public-safe semantic representation excluding confidential ownership secrets."""
        parts = [
            f"type: {report.report_type}",
            f"category: {report.category}",
            f"title: {report.title}",
            f"description: {report.description}",
            f"brand: {report.brand or ''}",
            f"model: {report.model_name or ''}",
            f"color: {report.primary_color or ''} {' '.join(report.secondary_colors)}",
            f"material: {report.material or ''}",
            f"shape: {report.shape or ''}",
            f"features: {' '.join(report.distinctive_features)}",
            f"markings: {' '.join(report.visible_markings)}",
            f"condition: {report.condition or ''}",
            f"area: {report.location_text}",
        ]
        return "\n".join(p for p in parts if not p.endswith(": "))

    async def get_or_create_report_embedding(self, report: ReportRecord) -> EmbeddingRecord:
        model_id = self._active_embedding_model()
        if report.embedding_id:
            existing = await self._embeddings.get(report.embedding_id)
            if existing is not None and existing.model_identifier == model_id:
                return existing

        text = self.build_report_embedding_text(report)
        cache_key = self.build_embedding_cache_key(text=text, model_id=model_id)
        cached = await self._embeddings.get_by_cache_key(cache_key)
        if cached is not None:
            return cached

        out = await self._provider.generate_embedding(text=text)
        actual_cache_key = self.build_embedding_cache_key(text=text, model_id=out.model_identifier)
        existing_actual = await self._embeddings.get_by_cache_key(actual_cache_key)
        if existing_actual is not None:
            return existing_actual

        record = EmbeddingRecord(
            id=f"emb_{uuid.uuid4().hex[:16]}",
            report_id=report.id,
            cache_key=actual_cache_key,
            model_identifier=out.model_identifier,
            embedding_mode=out.embedding_mode,
            dimensions=len(out.vector),
            vector=out.vector,
        )
        return await self._embeddings.save(record)

    async def chat_detective(
        self,
        *,
        system_instruction: str,
        grounded_context: str,
        user_message: str,
    ) -> DetectiveOutput:
        return await self._provider.generate_detective_reply(
            system_instruction=system_instruction,
            grounded_context=grounded_context,
            user_message=user_message,
        )
