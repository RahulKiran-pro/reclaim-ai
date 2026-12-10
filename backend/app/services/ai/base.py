"""Abstract interfaces for AI evidence extraction, semantic embeddings, and grounded generation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.api import AnalysisMode, ExtractedEvidence, ProviderStatus


@dataclass(frozen=True)
class ImagePayload:
    """Sanitized image bytes ready for multimodal analysis."""

    content: bytes
    content_type: str
    sha256: str


@dataclass(frozen=True)
class RawExtractionOutput:
    """Raw output from an AI or fallback extraction provider before caching wrap."""

    evidence: ExtractedEvidence
    suggested_title: str | None
    suggested_description: str | None
    analysis_mode: AnalysisMode
    model_identifier: str
    provider_status: ProviderStatus = "deterministic_fallback"
    provider_warning: str | None = None


@dataclass(frozen=True)
class EmbeddingOutput:
    """Embedding vector with provenance."""

    vector: list[float]
    embedding_mode: AnalysisMode
    model_identifier: str
    provider_status: ProviderStatus = "deterministic_fallback"


@dataclass(frozen=True)
class DetectiveOutput:
    """Conversational response with provenance."""

    reply: str
    mode: AnalysisMode
    model_identifier: str
    provider_status: ProviderStatus = "deterministic_fallback"
    safety_notice: str | None = None


class AIProvider(ABC):
    """Provider interface implemented by GeminiAIProvider and FallbackAIProvider."""

    @abstractmethod
    async def extract_evidence(
        self,
        *,
        title: str,
        description: str,
        category_hint: str | None,
        images: list[ImagePayload],
    ) -> RawExtractionOutput: ...

    @abstractmethod
    async def generate_embedding(self, *, text: str) -> EmbeddingOutput: ...

    @abstractmethod
    async def generate_detective_reply(
        self,
        *,
        system_instruction: str,
        grounded_context: str,
        user_message: str,
    ) -> DetectiveOutput: ...
