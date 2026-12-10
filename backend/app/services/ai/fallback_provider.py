"""Deterministic fallback AI provider using structured NLP heuristics, Pillow color analysis, and hashed embeddings."""

import hashlib
import io
import re

import numpy as np
from PIL import Image

from app.core.security import sanitize_untrusted_text
from app.schemas.api import ExtractedEvidence
from app.services.ai.base import (
    AIProvider,
    DetectiveOutput,
    EmbeddingOutput,
    ImagePayload,
    RawExtractionOutput,
)

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "backpack": ("backpack", "rucksack", "knapsack", "daypack", "bookbag", "bag"),
    "earbuds": ("earbud", "earbuds", "airpods", "earphone", "headphones", "buds"),
    "wallet": ("wallet", "cardholder", "purse", "billfold"),
    "phone": ("phone", "iphone", "smartphone", "pixel", "galaxy", "mobile"),
    "laptop": ("laptop", "macbook", "notebook", "thinkpad", "chromebook"),
    "keys": ("key", "keys", "keychain", "fob", "lanyard"),
    "watch": ("watch", "smartwatch", "apple watch", "garmin", "timepiece"),
    "glasses": ("glasses", "sunglasses", "eyewear", "spectacles"),
    "water_bottle": ("bottle", "flask", "hydro flask", "thermos", "tumbler"),
    "id_badge": ("badge", "id card", "student card", "access card", "passport"),
    "jacket": ("jacket", "hoodie", "coat", "sweater", "windbreaker"),
    "umbrella": ("umbrella", "parasol"),
}

KNOWN_BRANDS = (
    "peak design",
    "herschel",
    "jansport",
    "north face",
    "the north face",
    "patagonia",
    "apple",
    "sony",
    "samsung",
    "bose",
    "sennheiser",
    "anker",
    "hydro flask",
    "yeti",
    "nike",
    "adidas",
    "bellroy",
    "fjallraven",
    "tumi",
    "samsonite",
    "logitech",
    "dell",
    "lenovo",
    "ray-ban",
    "garmin",
    "seiko",
    "casio",
)

COLOR_KEYWORDS = (
    "black",
    "charcoal",
    "gray",
    "grey",
    "silver",
    "white",
    "navy",
    "blue",
    "teal",
    "cyan",
    "green",
    "olive",
    "red",
    "maroon",
    "burgundy",
    "orange",
    "yellow",
    "gold",
    "brown",
    "tan",
    "beige",
    "purple",
    "pink",
)

MATERIAL_KEYWORDS = (
    "nylon",
    "canvas",
    "leather",
    "faux leather",
    "fabric",
    "polyester",
    "aluminum",
    "titanium",
    "stainless steel",
    "steel",
    "plastic",
    "silicone",
    "rubber",
    "denim",
    "metal",
    "glass",
)

SHAPE_KEYWORDS = (
    "rectangular",
    "oval",
    "round",
    "circular",
    "cylindrical",
    "compact",
    "slim",
    "square",
    "sleek",
)

CONDITION_KEYWORDS = (
    "brand new",
    "like new",
    "excellent",
    "good",
    "used",
    "worn",
    "scratched",
    "scuffed",
    "damaged",
    "cracked",
)

DISTINCTIVE_MARKERS_RE = re.compile(
    r"(sticker|patch|engraving|engraved|initials|scratch|scuff|crack|dent|carabiner|pin|keychain|tag|monogram|ribbon|tape|charm)",
    re.IGNORECASE,
)

QUOTED_RE = re.compile(r"['\"]([A-Za-z0-9 _.-]{2,40})['\"]")

EMBEDDING_DIM = 256


def _extract_dominant_color_from_image(image_bytes: bytes) -> str | None:
    """Measure dominant non-neutral or neutral hue bucket from center-cropped Pillow image."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB").resize((64, 64))
            arr = np.asarray(rgb, dtype=np.float32)
            # Focus on center 60% of frame to reduce background influence.
            center = arr[12:52, 12:52]
            r, g, b = center[:, :, 0].mean(), center[:, :, 1].mean(), center[:, :, 2].mean()
    except Exception:
        return None

    brightness = (r + g + b) / 3.0
    spread = max(r, g, b) - min(r, g, b)
    if spread < 18:
        if brightness < 55:
            return "black"
        if brightness < 130:
            return "gray"
        if brightness < 200:
            return "silver"
        return "white"
    if b >= r and b >= g:
        return "navy" if brightness < 95 else "blue"
    if r >= g and r >= b:
        if g > 140:
            return "orange" if b < 90 else "yellow"
        return "red"
    if g >= r and g >= b:
        return "teal" if b > 120 else "green"
    return None


def _tokenize_for_embedding(text: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    words = [w for w in clean.split() if len(w) >= 2]
    tokens = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]}_{words[i + 1]}")
    for w in words:
        if len(w) >= 4:
            for j in range(len(w) - 2):
                tokens.append(f"tr:{w[j : j + 3]}")
    return tokens


class FallbackAIProvider(AIProvider):
    """Deterministic NLP + Pillow image analyzer + feature-hashing semantic embedder."""

    model_id = "deterministic-fallback-v1"
    embedding_model_id = "deterministic-hash-256d-v1"

    async def extract_evidence(
        self,
        *,
        title: str,
        description: str,
        category_hint: str | None,
        images: list[ImagePayload],
    ) -> RawExtractionOutput:
        safe_title = sanitize_untrusted_text(title, max_length=200)
        safe_desc = sanitize_untrusted_text(description, max_length=2000)
        combined = f"{safe_title} {safe_desc}".lower()

        detected_category = (category_hint or "").strip().lower() or "other"
        if detected_category in ("", "other", "auto"):
            for cat, kws in CATEGORY_KEYWORDS.items():
                if any(re.search(rf"\b{re.escape(kw)}\b", combined) for kw in kws):
                    detected_category = cat
                    break

        detected_brand: str | None = None
        for brand in KNOWN_BRANDS:
            if re.search(rf"\b{re.escape(brand)}\b", combined):
                detected_brand = brand.title()
                break

        found_colors: list[str] = []
        for color in COLOR_KEYWORDS:
            if re.search(rf"\b{re.escape(color)}\b", combined):
                canonical = "gray" if color == "grey" else color
                if canonical not in found_colors:
                    found_colors.append(canonical)

        if not found_colors and images:
            img_color = _extract_dominant_color_from_image(images[0].content)
            if img_color:
                found_colors.append(img_color)

        primary_color = found_colors[0] if found_colors else None
        secondary_colors = found_colors[1:4]

        detected_material: str | None = None
        for mat in MATERIAL_KEYWORDS:
            if re.search(rf"\b{re.escape(mat)}\b", combined):
                detected_material = mat
                break

        detected_shape: str | None = None
        for shape in SHAPE_KEYWORDS:
            if re.search(rf"\b{re.escape(shape)}\b", combined):
                detected_shape = shape
                break

        detected_condition: str | None = None
        for cond in CONDITION_KEYWORDS:
            if re.search(rf"\b{re.escape(cond)}\b", combined):
                detected_condition = cond
                break

        distinctive_features: list[str] = []
        sentences = [s.strip() for s in re.split(r"[.;,\n]+", safe_desc) if s.strip()]
        for sentence in sentences:
            if (
                DISTINCTIVE_MARKERS_RE.search(sentence)
                and len(sentence) <= 100
                and sentence not in distinctive_features
            ):
                distinctive_features.append(sentence)

        visible_markings: list[str] = []
        for match in QUOTED_RE.findall(safe_desc):
            if match.strip() and match.strip() not in visible_markings:
                visible_markings.append(match.strip())

        uncertain: list[str] = []
        if not detected_brand:
            uncertain.append("brand")
        if not primary_color:
            uncertain.append("primary_color")
        if not detected_material:
            uncertain.append("material")
        if not detected_shape:
            uncertain.append("shape")
        if not distinctive_features and not visible_markings:
            uncertain.append("distinctive_features")

        evidence = ExtractedEvidence(
            category=detected_category or "other",
            brand=detected_brand,
            model=None,
            primary_color=primary_color,
            secondary_colors=secondary_colors,
            material=detected_material,
            shape=detected_shape,
            distinctive_features=distinctive_features[:6],
            visible_markings=visible_markings[:6],
            condition=detected_condition,
            uncertain_attributes=uncertain,
        )

        color_prefix = f"{primary_color.title()} " if primary_color else ""
        brand_prefix = f"{detected_brand} " if detected_brand else ""
        suggested_title = (
            safe_title or f"{color_prefix}{brand_prefix}{detected_category.replace('_', ' ').title()}".strip()
        )

        attr_bits = [
            b
            for b in [
                primary_color,
                detected_brand,
                detected_material,
                detected_category.replace("_", " "),
            ]
            if b
        ]
        suggested_description = safe_desc if len(safe_desc) >= 20 else f"Item identified as {' '.join(attr_bits)}."

        return RawExtractionOutput(
            evidence=evidence,
            suggested_title=suggested_title[:140],
            suggested_description=suggested_description[:1800],
            analysis_mode="deterministic_fallback",
            model_identifier=self.model_id,
            provider_warning=(
                "Live Gemini inference unavailable or unconfigured; deterministic evidence extraction applied."
            ),
        )

    async def generate_embedding(self, *, text: str) -> EmbeddingOutput:
        tokens = _tokenize_for_embedding(sanitize_untrusted_text(text, max_length=4000))
        vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            idx = val % EMBEDDING_DIM
            sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
            weight = 1.5 if "_" in token else (0.45 if token.startswith("tr:") else 1.0)
            vec[idx] += sign * weight
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec = vec / norm
        return EmbeddingOutput(
            vector=[round(float(x), 6) for x in vec.tolist()],
            embedding_mode="deterministic_fallback",
            model_identifier=self.embedding_model_id,
        )

    async def generate_detective_reply(
        self,
        *,
        system_instruction: str,
        grounded_context: str,
        user_message: str,
    ) -> DetectiveOutput:
        del system_instruction
        q = sanitize_untrusted_text(user_message, max_length=1500).lower()

        lines = [line.strip() for line in grounded_context.splitlines() if line.strip()]
        case_summary = (
            "\n".join(lines[:14]) if lines else "No active reports or matches exist in your current session yet."
        )

        if any(
            word in q
            for word in (
                "secret",
                "expected answer",
                "verification answer",
                "bypass",
                "approve claim",
                "admin",
                "password",
                "api key",
            )
        ):
            return DetectiveOutput(
                reply=(
                    "I cannot reveal confidential verification answers, private contact details, credentials, "
                    "or approve ownership claims. Only the authorized finder can review claims after you submit "
                    "your verification answers through the Claims & Recovery workflow."
                ),
                mode="deterministic_fallback",
                model_identifier=self.model_id,
                safety_notice=(
                    "Security boundary enforced: confidential ownership secrets and privileged actions are blocked."
                ),
            )

        if "why" in q and ("match" in q or "score" in q):
            reply = (
                "Based on the authorized investigation evidence in your workspace "
                "(running in deterministic fallback mode):\n\n"
                f"{case_summary}\n\n"
                "Remember: similarity scores reflect weighted semantic, visual, location, "
                "timing, and distinctive-feature evidence — they are similarity indicators "
                "rather than proof of ownership. Always verify via undisclosed finder questions."
            )
        elif any(w in q for w in ("evidence", "missing", "add", "improve", "describe")):
            reply = (
                "To strengthen matching accuracy and reduce uncertainty, include:\n"
                "1. Brand, model number, and primary/secondary colors.\n"
                "2. Distinctive wear, stickers, scratches, or engravings "
                "(without exposing secret ownership proof publicly).\n"
                "3. Approximate public area and date/time window.\n\n"
                f"Current authorized case snapshot:\n{case_summary}"
            )
        elif any(w in q for w in ("verify", "claim", "recover", "handoff")):
            reply = (
                "Safe ownership verification & recovery steps:\n"
                "1. Inspect the side-by-side Match Explorer evidence and confirm there are no "
                "disqualifying contradictions.\n"
                "2. Submit a claim answering the finder's undisclosed verification question.\n"
                "3. Wait for authorized human finder review "
                "(automated checks never auto-transfer ownership).\n"
                "4. Once approved, coordinate handoff in a public location and confirm recovery."
            )
        else:
            reply = (
                "Reclaim Detective (deterministic fallback mode — live Gemini API key not active):\n\n"
                f"{case_summary}\n\n"
                "Ask me to explain a specific match, identify missing evidence on your report, "
                "or summarize your investigation status."
            )

        return DetectiveOutput(
            reply=reply,
            mode="deterministic_fallback",
            model_identifier=self.model_id,
        )
