"""Deterministic hybrid evidence matching scorer with contradiction detection and coverage normalization."""

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from app.core.config import Settings
from app.models.domain import ReportRecord
from app.schemas.api import ComponentScore, ContradictionItem

_CATEGORY_SYNONYMS: tuple[frozenset[str], ...] = (
    frozenset({"backpack", "bag", "rucksack", "daypack", "bookbag", "knapsack"}),
    frozenset({"earbuds", "headphones", "earphones", "airpods", "buds"}),
    frozenset({"wallet", "cardholder", "purse"}),
    frozenset({"phone", "smartphone", "mobile"}),
    frozenset({"laptop", "notebook", "computer"}),
    frozenset({"water_bottle", "bottle", "flask", "thermos", "tumbler"}),
    frozenset({"keys", "keychain", "fob"}),
    frozenset({"glasses", "sunglasses", "eyewear"}),
    frozenset({"id_badge", "badge", "id_card", "card"}),
)

_COLOR_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"black", "charcoal", "obsidian", "onyx"}),
    frozenset({"gray", "grey", "silver", "slate"}),
    frozenset({"blue", "navy", "cobalt", "indigo"}),
    frozenset({"teal", "cyan", "turquoise"}),
    frozenset({"red", "maroon", "burgundy", "crimson"}),
    frozenset({"brown", "tan", "beige", "khaki", "leather"}),
    frozenset({"green", "olive", "forest"}),
    frozenset({"yellow", "gold"}),
)

_MATERIAL_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"fabric", "nylon", "canvas", "polyester", "cloth", "denim"}),
    frozenset({"metal", "aluminum", "aluminium", "steel", "stainless steel", "titanium"}),
    frozenset({"leather", "faux leather", "suede"}),
    frozenset({"plastic", "polycarbonate", "silicone", "rubber"}),
)

_CONDITION_ORDER = {
    "brand new": 4,
    "new": 4,
    "like new": 4,
    "excellent": 3,
    "good": 2,
    "used": 1,
    "worn": 1,
    "scratched": 0,
    "scuffed": 0,
    "damaged": 0,
    "cracked": 0,
}

_LOC_STOPWORDS = frozenset(
    {"near", "the", "at", "in", "on", "of", "by", "area", "building", "floor", "room", "station"}
)


@dataclass(frozen=True)
class MatchEvaluationResult:
    """Complete deterministic output of comparing a lost report against a found report."""

    overall_score: float
    evidence_coverage: float
    semantic_score: float | None
    visual_score: float | None
    geographical_score: float | None
    temporal_score: float | None
    distinctive_score: float | None
    distance_km: float | None
    components: list[ComponentScore]
    supporting_evidence: list[str]
    contradictory_evidence: list[ContradictionItem]
    missing_information: list[str]


def cosine_similarity(vec_a: list[float] | None, vec_b: list[float] | None) -> float | None:
    """Compute normalized cosine similarity in [0, 1], safely handling invalid or zero vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return None
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    if not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):
        return None
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return None
    cos = float(np.dot(a, b) / (norm_a * norm_b))
    return round(max(0.0, min(1.0, cos)), 4)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 coordinates in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r * c, 3)


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    if cleaned in ("", "unknown", "none", "n/a", "null", "other"):
        return None
    return cleaned


def _same_family(a: str, b: str, families: tuple[frozenset[str], ...]) -> bool:
    return any(a in fam and b in fam for fam in families)


def _tokenize_phrase(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 2}


def _evaluate_visual_attributes(
    lost: ReportRecord, found: ReportRecord
) -> tuple[float | None, list[str], list[ContradictionItem], list[str], float]:
    supporting: list[str] = []
    contradictions: list[ContradictionItem] = []
    missing: list[str] = []

    weighted_sum = 0.0
    available_weight = 0.0
    total_possible_attrs = 6
    known_pair_count = 0

    # 1. Category (0.30)
    cat_a = _norm(lost.category)
    cat_b = _norm(found.category)
    if cat_a and cat_b:
        known_pair_count += 1
        available_weight += 0.30
        if cat_a == cat_b:
            weighted_sum += 0.30 * 1.0
            supporting.append(f"Category matches ({cat_a}).")
        elif _same_family(cat_a, cat_b, _CATEGORY_SYNONYMS):
            weighted_sum += 0.30 * 0.72
            supporting.append(f"Category is compatible ({cat_a} vs {cat_b}).")
        else:
            contradictions.append(
                ContradictionItem(
                    contradiction_type="incompatible_category",
                    severity="strong",
                    penalty=0.35,
                    description=f"Incompatible item categories: lost '{cat_a}' vs found '{cat_b}'.",
                )
            )
    else:
        missing.append("Item category is missing on one or both reports.")

    # 2. Colors (0.22)
    col_a = _norm(lost.primary_color)
    col_b = _norm(found.primary_color)
    sec_a = {_norm(c) for c in lost.secondary_colors if _norm(c)}
    sec_b = {_norm(c) for c in found.secondary_colors if _norm(c)}
    if col_a and col_b:
        known_pair_count += 1
        available_weight += 0.22
        if col_a == col_b:
            weighted_sum += 0.22 * 1.0
            supporting.append(f"Primary color matches ({col_a}).")
        elif _same_family(col_a, col_b, _COLOR_FAMILIES):
            weighted_sum += 0.22 * 0.65
            supporting.append(f"Primary colors belong to the same shade family ({col_a} vs {col_b}).")
        elif col_a in sec_b or col_b in sec_a:
            weighted_sum += 0.22 * 0.55
            supporting.append(f"Secondary color overlaps ({col_a} / {col_b}).")
        else:
            contradictions.append(
                ContradictionItem(
                    contradiction_type="conflicting_color",
                    severity="moderate",
                    penalty=0.12,
                    description=f"Primary color differs: lost '{col_a}' vs found '{col_b}'.",
                )
            )
    else:
        missing.append("Primary color is missing on one or both reports.")

    # 3. Brand (0.18)
    brand_a = _norm(lost.brand)
    brand_b = _norm(found.brand)
    if brand_a and brand_b:
        known_pair_count += 1
        available_weight += 0.18
        if brand_a == brand_b:
            weighted_sum += 0.18 * 1.0
            supporting.append(f"Brand matches ({lost.brand}).")
        elif brand_a in brand_b or brand_b in brand_a:
            weighted_sum += 0.18 * 0.8
            supporting.append(f"Brand closely matches ({lost.brand} / {found.brand}).")
        else:
            contradictions.append(
                ContradictionItem(
                    contradiction_type="conflicting_brand",
                    severity="strong",
                    penalty=0.22,
                    description=f"Conflicting brand: lost '{lost.brand}' vs found '{found.brand}'.",
                )
            )
    else:
        missing.append("Visible brand is not confirmed on both reports.")

    # 4. Material (0.12)
    mat_a = _norm(lost.material)
    mat_b = _norm(found.material)
    if mat_a and mat_b:
        known_pair_count += 1
        available_weight += 0.12
        if mat_a == mat_b:
            weighted_sum += 0.12 * 1.0
            supporting.append(f"Material matches ({mat_a}).")
        elif _same_family(mat_a, mat_b, _MATERIAL_FAMILIES):
            weighted_sum += 0.12 * 0.72
            supporting.append(f"Materials are compatible ({mat_a} vs {mat_b}).")
        else:
            weighted_sum += 0.12 * 0.1
            contradictions.append(
                ContradictionItem(
                    contradiction_type="conflicting_material",
                    severity="minor",
                    penalty=0.06,
                    description=f"Material differs: lost '{mat_a}' vs found '{mat_b}'.",
                )
            )
    else:
        missing.append("Material is unknown on one or both reports.")

    # 5. Shape (0.10)
    shape_a = _norm(lost.shape)
    shape_b = _norm(found.shape)
    if shape_a and shape_b:
        known_pair_count += 1
        available_weight += 0.10
        if shape_a == shape_b:
            weighted_sum += 0.10 * 1.0
            supporting.append(f"Shape matches ({shape_a}).")
        else:
            weighted_sum += 0.10 * 0.2
    else:
        missing.append("Shape is not specified on both reports.")

    # 6. Condition (0.08)
    cond_a = _norm(lost.condition)
    cond_b = _norm(found.condition)
    if cond_a and cond_b:
        known_pair_count += 1
        available_weight += 0.08
        if cond_a == cond_b:
            weighted_sum += 0.08 * 1.0
            supporting.append(f"Observed condition aligns ({cond_a}).")
        else:
            ord_a = _CONDITION_ORDER.get(cond_a)
            ord_b = _CONDITION_ORDER.get(cond_b)
            if ord_a is not None and ord_b is not None and abs(ord_a - ord_b) <= 1:
                weighted_sum += 0.08 * 0.7
            else:
                weighted_sum += 0.08 * 0.25
    else:
        missing.append("Condition is missing on one or both reports.")

    attr_coverage = known_pair_count / total_possible_attrs
    if available_weight == 0.0:
        return None, supporting, contradictions, missing, attr_coverage
    score = round(max(0.0, min(1.0, weighted_sum / available_weight)), 4)
    return score, supporting, contradictions, missing, attr_coverage


def _evaluate_geographical(
    lost: ReportRecord, found: ReportRecord
) -> tuple[float | None, float | None, list[str], list[ContradictionItem], list[str]]:
    supporting: list[str] = []
    contradictions: list[ContradictionItem] = []
    missing: list[str] = []

    if (
        lost.latitude is not None
        and lost.longitude is not None
        and found.latitude is not None
        and found.longitude is not None
    ):
        dist = haversine_km(lost.latitude, lost.longitude, found.latitude, found.longitude)
        if dist <= 0.5:
            score = 1.0
        elif dist <= 5.0:
            score = 1.0 - 0.25 * ((dist - 0.5) / 4.5)
        elif dist <= 25.0:
            score = 0.75 - 0.40 * ((dist - 5.0) / 20.0)
        elif dist <= 100.0:
            score = 0.35 - 0.30 * ((dist - 25.0) / 75.0)
        else:
            score = 0.0

        score = round(max(0.0, min(1.0, score)), 4)
        if dist <= 5.0:
            supporting.append(f"Locations are close (~{dist:.1f} km apart).")
        elif dist > 100.0:
            contradictions.append(
                ContradictionItem(
                    contradiction_type="incompatible_location",
                    severity="strong",
                    penalty=0.20,
                    description=f"Reported locations are {dist:.1f} km apart, making proximity unlikely.",
                )
            )
        return score, dist, supporting, contradictions, missing

    loc_a = _tokenize_phrase(lost.location_text) - _LOC_STOPWORDS
    loc_b = _tokenize_phrase(found.location_text) - _LOC_STOPWORDS
    if loc_a and loc_b:
        union = loc_a | loc_b
        jaccard = len(loc_a & loc_b) / len(union) if union else 0.0
        score = round(min(0.85, 0.15 + 0.70 * jaccard) if jaccard > 0 else 0.15, 4)
        if jaccard > 0:
            supporting.append("Approximate location descriptions share area keywords.")
        else:
            contradictions.append(
                ContradictionItem(
                    contradiction_type="location_mismatch",
                    severity="minor",
                    penalty=0.06,
                    description=(
                        f"Coarse location texts do not overlap ('{lost.location_text}' vs '{found.location_text}')."
                    ),
                )
            )
        return score, None, supporting, contradictions, missing

    missing.append("Coordinates or location descriptors were insufficient for proximity scoring.")
    return None, None, supporting, contradictions, missing


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _evaluate_temporal(
    lost: ReportRecord, found: ReportRecord
) -> tuple[float | None, list[str], list[ContradictionItem], list[str]]:
    supporting: list[str] = []
    contradictions: list[ContradictionItem] = []
    missing: list[str] = []

    lost_dt = _ensure_utc(lost.event_time)
    found_dt = _ensure_utc(found.event_time)
    delta_hours = (found_dt - lost_dt).total_seconds() / 3600.0

    if delta_hours < -2.0:
        contradictions.append(
            ContradictionItem(
                contradiction_type="impossible_timeline",
                severity="strong",
                penalty=0.25,
                description=(f"Found timestamp precedes lost timestamp by {abs(delta_hours):.1f} hours."),
            )
        )
        return 0.0, supporting, contradictions, missing

    if -2.0 <= delta_hours < 0.0:
        supporting.append("Reported timestamps fall within a 2-hour reporting margin.")
        return 0.75, supporting, contradictions, missing

    if delta_hours <= 24.0:
        supporting.append(f"Found {delta_hours:.1f} hours after the item was reported lost.")
        return 1.0, supporting, contradictions, missing
    if delta_hours <= 168.0:
        score = 1.0 - 0.25 * ((delta_hours - 24.0) / 144.0)
        supporting.append(f"Found {delta_hours / 24.0:.1f} days after loss.")
        return round(score, 4), supporting, contradictions, missing
    if delta_hours <= 720.0:
        score = 0.75 - 0.30 * ((delta_hours - 168.0) / 552.0)
        return round(score, 4), supporting, contradictions, missing

    missing.append("More than 30 days elapsed between lost and found timestamps.")
    return 0.25, supporting, contradictions, missing


def _evaluate_distinctive(
    lost: ReportRecord, found: ReportRecord
) -> tuple[float | None, list[str], list[ContradictionItem], list[str]]:
    supporting: list[str] = []
    contradictions: list[ContradictionItem] = []
    missing: list[str] = []

    lost_traits = [t.strip() for t in (lost.distinctive_features + lost.visible_markings) if t.strip()]
    found_traits = [t.strip() for t in (found.distinctive_features + found.visible_markings) if t.strip()]

    if not lost_traits or not found_traits:
        missing.append("Distinctive features or visible markings are absent on at least one report.")
        return None, supporting, contradictions, missing

    best_matches: list[float] = []
    matched_descriptions: list[str] = []
    for lt in lost_traits:
        lt_tokens = _tokenize_phrase(lt)
        best = 0.0
        best_ft = ""
        for ft in found_traits:
            ft_tokens = _tokenize_phrase(ft)
            if not lt_tokens or not ft_tokens:
                continue
            overlap = len(lt_tokens & ft_tokens) / max(1, min(len(lt_tokens), len(ft_tokens)))
            if overlap > best:
                best = overlap
                best_ft = ft
        best_matches.append(best)
        if best >= 0.5 and best_ft:
            matched_descriptions.append(f"'{lt}' aligns with '{best_ft}'")

    avg_score = sum(best_matches) / len(best_matches) if best_matches else 0.0
    if matched_descriptions:
        supporting.append("Distinctive evidence aligns: " + "; ".join(matched_descriptions[:3]) + ".")
        return round(max(0.0, min(1.0, avg_score)), 4), supporting, contradictions, missing

    contradictions.append(
        ContradictionItem(
            contradiction_type="distinctive_mismatch",
            severity="moderate",
            penalty=0.14,
            description=("Stated distinctive markings/features do not align between the lost and found reports."),
        )
    )
    return round(avg_score, 4), supporting, contradictions, missing


def evaluate_match(
    *,
    lost: ReportRecord,
    found: ReportRecord,
    lost_embedding: list[float] | None,
    found_embedding: list[float] | None,
    settings: Settings,
    lost_embedding_model: str | None = None,
    found_embedding_model: str | None = None,
) -> MatchEvaluationResult:
    """Compute explainable deterministic hybrid similarity score and evidence breakdown."""
    supporting: list[str] = []
    contradictions: list[ContradictionItem] = []
    missing: list[str] = []

    # 1. Semantic similarity (never compare vectors from different embedding models/spaces)
    models_compatible = (
        lost_embedding_model is None or found_embedding_model is None or lost_embedding_model == found_embedding_model
    )
    if not models_compatible:
        semantic_score = None
        missing.append(
            f"Embedding model mismatch ({lost_embedding_model} vs {found_embedding_model}); "
            "semantic comparison skipped."
        )
    else:
        semantic_score = cosine_similarity(lost_embedding, found_embedding)
        if semantic_score is not None:
            if semantic_score >= 0.70:
                supporting.append(f"High semantic narrative similarity ({semantic_score:.0%}).")
            elif semantic_score >= 0.45:
                supporting.append(f"Moderate semantic narrative similarity ({semantic_score:.0%}).")
        else:
            missing.append("Compatible semantic embeddings unavailable for one or both reports.")

    # 2. Visual attributes
    visual_score, vis_sup, vis_con, vis_miss, attr_coverage = _evaluate_visual_attributes(lost, found)
    supporting.extend(vis_sup)
    contradictions.extend(vis_con)
    missing.extend(vis_miss)

    # 3. Geographical proximity
    geo_score, distance_km, geo_sup, geo_con, geo_miss = _evaluate_geographical(lost, found)
    supporting.extend(geo_sup)
    contradictions.extend(geo_con)
    missing.extend(geo_miss)

    # 4. Temporal compatibility
    temp_score, temp_sup, temp_con, temp_miss = _evaluate_temporal(lost, found)
    supporting.extend(temp_sup)
    contradictions.extend(temp_con)
    missing.extend(temp_miss)

    # 5. Distinctive evidence
    dist_score, dist_sup, dist_con, dist_miss = _evaluate_distinctive(lost, found)
    supporting.extend(dist_sup)
    contradictions.extend(dist_con)
    missing.extend(dist_miss)

    components = [
        ComponentScore(
            name="semantic",
            score=semantic_score,
            weight=settings.weight_semantic,
            available=semantic_score is not None,
            summary=(
                f"Cosine similarity {semantic_score:.0%}"
                if semantic_score is not None
                else "Embedding unavailable or incompatible"
            ),
        ),
        ComponentScore(
            name="visual",
            score=visual_score,
            weight=settings.weight_visual,
            available=visual_score is not None,
            summary=(
                f"Visual attribute agreement {visual_score:.0%}"
                if visual_score is not None
                else "Insufficient visual attributes"
            ),
        ),
        ComponentScore(
            name="geographical",
            score=geo_score,
            weight=settings.weight_geographical,
            available=geo_score is not None,
            summary=(
                f"Proximity score {geo_score:.0%}"
                + (f" ({distance_km:.1f} km)" if distance_km is not None else " (text overlap)")
                if geo_score is not None
                else "Location missing"
            ),
        ),
        ComponentScore(
            name="temporal",
            score=temp_score,
            weight=settings.weight_temporal,
            available=temp_score is not None,
            summary=(f"Timeline compatibility {temp_score:.0%}" if temp_score is not None else "Timestamps missing"),
        ),
        ComponentScore(
            name="distinctive",
            score=dist_score,
            weight=settings.weight_distinctive,
            available=dist_score is not None,
            summary=(
                f"Distinctive evidence alignment {dist_score:.0%}"
                if dist_score is not None
                else "Distinctive markings missing on at least one report"
            ),
        ),
    ]

    effective_weights = {
        "visual": settings.weight_visual * (0.35 + 0.65 * attr_coverage),
        "geographical": (settings.weight_geographical * (1.0 if distance_km is not None else 0.75)),
    }

    available_weight = 0.0
    weighted_sum = 0.0
    for comp in components:
        if comp.available and comp.score is not None:
            eff_w = effective_weights.get(comp.name, comp.weight)
            available_weight += eff_w
            weighted_sum += comp.score * eff_w

    raw_weighted = (weighted_sum / available_weight) if available_weight > 0.0 else 0.0

    evidence_coverage = round(max(0.0, min(1.0, 0.55 * available_weight + 0.45 * attr_coverage)), 4)

    # Sparse evidence dampening prevents misleading high confidence on minimal descriptions.
    if evidence_coverage < 0.75:
        dampening = min(1.0, 0.42 + 0.68 * evidence_coverage)
        damped = raw_weighted * dampening
        missing.append(f"Limited evidence coverage ({evidence_coverage:.0%}) tempered the similarity indicator.")
    else:
        damped = raw_weighted

    total_penalty = min(0.75, sum(c.penalty for c in contradictions))
    overall = max(0.0, min(0.99, damped - total_penalty))

    return MatchEvaluationResult(
        overall_score=round(overall, 4),
        evidence_coverage=evidence_coverage,
        semantic_score=semantic_score,
        visual_score=visual_score,
        geographical_score=geo_score,
        temporal_score=temp_score,
        distinctive_score=dist_score,
        distance_km=distance_km,
        components=components,
        supporting_evidence=supporting,
        contradictory_evidence=contradictions,
        missing_information=list(dict.fromkeys(missing)),
    )
