"""Synthetic 6-scenario demo seeder executing real AI/fallback analysis and hybrid matching."""

import base64
import hashlib
import io
import uuid
from datetime import UTC, datetime, timedelta

from PIL import Image, ImageDraw

from app.core.security import hash_verification_answer
from app.models.domain import MediaRecord, ReportRecord
from app.repositories.base import RepositoryRegistry
from app.schemas.api import (
    ClaimCreateRequest,
    ClaimRecoverRequest,
    ClaimReviewRequest,
    DemoSeedResponse,
    VerificationQuestionStored,
)
from app.services.ai.base import ImagePayload
from app.services.ai.service import AIService
from app.services.investigation.orchestrator import InvestigationOrchestrator
from app.services.notifications.notification_service import NotificationService
from app.services.verification.claim_service import ClaimVerificationService


def _render_synthetic_item_image(
    *,
    bg_color: tuple[int, int, int],
    item_color: tuple[int, int, int],
    accent_color: tuple[int, int, int],
    shape: str,
) -> bytes:
    """Generate clean minimal geometric item illustration locally via Pillow (no external assets)."""
    img = Image.new("RGB", (320, 240), bg_color)
    draw = ImageDraw.Draw(img)
    if shape == "backpack":
        draw.rounded_rectangle((95, 42, 225, 200), radius=22, fill=item_color, outline=accent_color, width=4)
        draw.arc((130, 22, 190, 62), start=180, end=360, fill=accent_color, width=5)
        draw.rounded_rectangle((112, 118, 208, 182), radius=10, fill=accent_color)
    elif shape == "earbuds":
        draw.rounded_rectangle((96, 62, 224, 178), radius=34, fill=item_color, outline=accent_color, width=4)
        draw.line((102, 108, 218, 108), fill=accent_color, width=3)
        draw.ellipse((146, 134, 174, 154), fill=accent_color)
    else:
        draw.rounded_rectangle((128, 36, 192, 206), radius=16, fill=item_color, outline=accent_color, width=4)
        draw.rectangle((140, 24, 180, 42), fill=accent_color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


class DemoSeederService:
    """Seeds an isolated, session-scoped 6-scenario demonstration using live scoring pipelines."""

    def __init__(
        self,
        *,
        repos: RepositoryRegistry,
        ai_service: AIService,
        orchestrator: InvestigationOrchestrator,
        claim_service: ClaimVerificationService,
        notifications: NotificationService,
    ) -> None:
        self._repos = repos
        self._ai = ai_service
        self._orchestrator = orchestrator
        self._claims = claim_service
        self._notifications = notifications

    async def _store_demo_image(
        self,
        *,
        session_id: str,
        bg_color: tuple[int, int, int],
        item_color: tuple[int, int, int],
        accent_color: tuple[int, int, int],
        shape: str,
    ) -> tuple[str, ImagePayload]:
        raw = _render_synthetic_item_image(
            bg_color=bg_color,
            item_color=item_color,
            accent_color=accent_color,
            shape=shape,
        )
        sha = hashlib.sha256(raw).hexdigest()
        media_id = f"med_{uuid.uuid4().hex[:14]}"
        await self._repos.media.create(
            MediaRecord(
                media_id=media_id,
                owner_session_id=session_id,
                demo_session_id=session_id,
                content_type="image/jpeg",
                content_b64=base64.b64encode(raw).decode("ascii"),
                sha256=sha,
                width=320,
                height=240,
            )
        )
        return media_id, ImagePayload(content=raw, content_type="image/jpeg", sha256=sha)

    async def _create_demo_report(
        self,
        *,
        session_id: str,
        report_type: str,
        title: str,
        category: str,
        description: str,
        brand: str | None,
        primary_color: str,
        secondary_colors: list[str],
        material: str,
        shape: str,
        distinctive_features: list[str],
        visible_markings: list[str],
        condition: str,
        location_text: str,
        latitude: float,
        longitude: float,
        event_time: datetime,
        confidential_details: str | None = None,
        verification_question: tuple[str, str] | None = None,
        image_spec: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], str] | None = None,
    ) -> ReportRecord:
        media_ids: list[str] = []
        images: list[ImagePayload] = []
        if image_spec:
            mid, payload = await self._store_demo_image(
                session_id=session_id,
                bg_color=image_spec[0],
                item_color=image_spec[1],
                accent_color=image_spec[2],
                shape=image_spec[3],
            )
            media_ids.append(mid)
            images.append(payload)

        analysis = await self._ai.analyze_evidence(
            title=title,
            description=description,
            category_hint=category,
            images=images,
        )

        questions: list[VerificationQuestionStored] = []
        if verification_question:
            questions.append(
                VerificationQuestionStored(
                    question_id=f"q_{uuid.uuid4().hex[:10]}",
                    prompt=verification_question[0],
                    answer_hash=hash_verification_answer(verification_question[1]),
                )
            )

        now = datetime.now(UTC)
        report = ReportRecord(
            id=f"rep_{uuid.uuid4().hex[:14]}",
            owner_session_id=session_id,
            demo_session_id=session_id,
            report_type=report_type,  # type: ignore[arg-type]
            status="open",
            title=title,
            category=category,
            description=description,
            brand=brand,
            primary_color=primary_color,
            secondary_colors=secondary_colors,
            material=material,
            shape=shape,
            distinctive_features=distinctive_features,
            visible_markings=visible_markings,
            condition=condition,
            location_text=location_text,
            latitude=latitude,
            longitude=longitude,
            event_time=event_time,
            media_ids=media_ids,
            extracted_evidence=analysis.evidence,
            analysis_mode=analysis.analysis_mode,
            confidential_details=confidential_details,
            verification_questions=questions,
            created_at=now,
            updated_at=now,
        )
        return await self._repos.reports.create(report)

    async def seed_demo(self, *, session_id: str) -> DemoSeedResponse:
        # Reset only this session's previous demo reports so re-seeding is clean and idempotent.
        deleted_ids = await self._repos.reports.delete_by_session(session_id, demo_only=True)
        if deleted_ids:
            await self._repos.matches.delete_by_report_ids(set(deleted_ids))

        now = datetime.now(UTC)
        reports: list[ReportRecord] = []

        # Scenario 1: Lost Backpack + Matching Found Backpack
        lost_backpack = await self._create_demo_report(
            session_id=session_id,
            report_type="lost",
            title="Black Peak Design Everyday Backpack 20L",
            category="backpack",
            description=(
                "Lost my black nylon Peak Design 20L commuter backpack with gray dividers, "
                "matte metal latch, and a small yellow carabiner clipped to the side strap."
            ),
            brand="Peak Design",
            primary_color="black",
            secondary_colors=["gray", "yellow"],
            material="nylon",
            shape="rectangular",
            distinctive_features=["yellow carabiner on side strap", "gray padded dividers"],
            visible_markings=["Mars Rover sticker inside front laptop sleeve"],
            condition="used",
            location_text="Central University Library, 2nd Floor Reading Wing",
            latitude=12.9716,
            longitude=77.5946,
            event_time=now - timedelta(hours=18),
            confidential_details="Contains a spiral notebook labeled 'Orbital Mechanics' inside pocket.",
            image_spec=((21, 31, 48), (24, 28, 36), (129, 140, 248), "backpack"),
        )
        reports.append(lost_backpack)

        found_backpack_match = await self._create_demo_report(
            session_id=session_id,
            report_type="found",
            title="Found Black Nylon Camera/Commuter Backpack",
            category="backpack",
            description=(
                "Found a black Peak Design nylon backpack left beside the study booths at Central Library. "
                "Has gray interior dividers and a yellow carabiner attached to the right strap."
            ),
            brand="Peak Design",
            primary_color="black",
            secondary_colors=["gray", "yellow"],
            material="nylon",
            shape="rectangular",
            distinctive_features=["yellow carabiner clipped to strap", "gray padded dividers"],
            visible_markings=["Mars Rover sticker visible inside laptop sleeve"],
            condition="used",
            location_text="Central University Library Security Desk",
            latitude=12.9721,
            longitude=77.5950,
            event_time=now - timedelta(hours=14),
            verification_question=(
                "What sticker is inside the front laptop sleeve?",
                "Mars Rover",
            ),
            image_spec=((21, 31, 48), (22, 26, 34), (45, 212, 191), "backpack"),
        )
        reports.append(found_backpack_match)

        # Scenario 2: Similar backpack with contradictory attributes (brand, material, color, features)
        found_backpack_contradiction = await self._create_demo_report(
            session_id=session_id,
            report_type="found",
            title="Found Navy Canvas Herschel Daypack",
            category="backpack",
            description=(
                "Found a navy blue canvas Herschel Heritage backpack near the campus food court. "
                "Brown faux-leather bottom, red enamel astronaut pin on front pocket."
            ),
            brand="Herschel",
            primary_color="navy",
            secondary_colors=["brown", "red"],
            material="canvas",
            shape="rectangular",
            distinctive_features=["red enamel astronaut pin on front pocket", "tan leather base"],
            visible_markings=["Herschel white woven patch"],
            condition="good",
            location_text="University Food Court South Patio",
            latitude=12.9742,
            longitude=77.5980,
            event_time=now - timedelta(hours=10),
            verification_question=(
                "What book title is written inside the front pocket?",
                "Dune",
            ),
            image_spec=((21, 31, 48), (30, 58, 108), (180, 120, 75), "backpack"),
        )
        reports.append(found_backpack_contradiction)

        # Scenario 4: Candidate with incompatible location (>400 km) & impossible timeline (found before lost!)
        found_backpack_incompatible = await self._create_demo_report(
            session_id=session_id,
            report_type="found",
            title="Found Black Commuter Bag at Coastal Rail Terminal",
            category="backpack",
            description="Black polyester commuter backpack turned into Coastal Terminal lost property.",
            brand="Peak Design",
            primary_color="black",
            secondary_colors=[],
            material="polyester",
            shape="rectangular",
            distinctive_features=["silver luggage tag"],
            visible_markings=[],
            condition="used",
            location_text="Coastal Harbor Rail Terminal",
            latitude=16.5062,
            longitude=80.6480,
            event_time=now - timedelta(hours=36),  # 18 hours BEFORE lost_backpack!
            verification_question=("What initials are on the luggage tag?", "AB"),
        )
        reports.append(found_backpack_incompatible)

        # Scenario 3: Lost Earbuds + Matching Found Earbuds (also hosts Scenario 5 incorrect claim)
        lost_earbuds = await self._create_demo_report(
            session_id=session_id,
            report_type="lost",
            title="Silver Sony WF-1000XM5 Wireless Earbuds",
            category="earbuds",
            description=(
                "Lost compact silver Sony wireless earbuds in matte oval charging case near Metro Platform B. "
                "Minor scuff on lower edge and small initials engraved inside the case lid."
            ),
            brand="Sony",
            primary_color="silver",
            secondary_colors=["gray"],
            material="plastic",
            shape="oval",
            distinctive_features=["scuff on lower case edge", "initials engraved inside lid"],
            visible_markings=["RK engraved inside charging lid"],
            condition="scratched",
            location_text="Indiranagar Metro Station Platform B",
            latitude=12.9784,
            longitude=77.6408,
            event_time=now - timedelta(hours=28),
            confidential_details="Bluetooth device name is 'Rahul-XM5'.",
            image_spec=((21, 31, 48), (195, 202, 214), (129, 140, 248), "earbuds"),
        )
        reports.append(lost_earbuds)

        found_earbuds = await self._create_demo_report(
            session_id=session_id,
            report_type="found",
            title="Found Silver Sony Wireless Earbuds in Charging Case",
            category="earbuds",
            description=(
                "Found silver oval Sony charging case with both earbuds near Metro turnstiles. "
                "Light scuff mark on edge and engraved initials inside the lid."
            ),
            brand="Sony",
            primary_color="silver",
            secondary_colors=["gray"],
            material="plastic",
            shape="oval",
            distinctive_features=["scuff mark on edge", "engraved initials inside lid"],
            visible_markings=["Engraved RK inside lid"],
            condition="scratched",
            location_text="Indiranagar Metro Station Lost & Found Kiosk",
            latitude=12.9788,
            longitude=77.6412,
            event_time=now - timedelta(hours=24),
            verification_question=(
                "What initials are engraved inside the charging case lid?",
                "RK",
            ),
            image_spec=((21, 31, 48), (205, 212, 222), (45, 212, 191), "earbuds"),
        )
        reports.append(found_earbuds)

        # Scenario 6: Verified & Authorized Recovery (Teal Water Bottle)
        lost_bottle = await self._create_demo_report(
            session_id=session_id,
            report_type="lost",
            title="Teal Hydro Flask 32oz Insulated Bottle",
            category="water_bottle",
            description=(
                "Lost teal stainless steel Hydro Flask 32oz bottle with black loop cap and mountain trail sticker."
            ),
            brand="Hydro Flask",
            primary_color="teal",
            secondary_colors=["black"],
            material="stainless steel",
            shape="cylindrical",
            distinctive_features=["summit trail decal near base"],
            visible_markings=["Summit Trail sticker"],
            condition="good",
            location_text="Tech Park Courtyard Cafe",
            latitude=12.9352,
            longitude=77.6245,
            event_time=now - timedelta(days=3),
            image_spec=((21, 31, 48), (45, 212, 191), (15, 23, 42), "bottle"),
        )
        reports.append(lost_bottle)

        found_bottle = await self._create_demo_report(
            session_id=session_id,
            report_type="found",
            title="Found Teal Stainless Steel Hydro Flask",
            category="water_bottle",
            description=(
                "Found teal stainless steel Hydro Flask bottle on Cafe Patio table with black cap and mountain sticker."
            ),
            brand="Hydro Flask",
            primary_color="teal",
            secondary_colors=["black"],
            material="stainless steel",
            shape="cylindrical",
            distinctive_features=["summit trail sticker near bottom"],
            visible_markings=["Summit Trail decal"],
            condition="good",
            location_text="Tech Park Courtyard Reception",
            latitude=12.9355,
            longitude=77.6248,
            event_time=now - timedelta(days=2, hours=20),
            verification_question=("What sticker is near the base of the bottle?", "Summit Trail"),
            image_spec=((21, 31, 48), (45, 212, 191), (241, 245, 249), "bottle"),
        )
        reports.append(found_bottle)

        # Execute real investigations across the 3 lost reports
        inv_bp, matches_bp = await self._orchestrator.run_investigation(report_id=lost_backpack.id)
        _, matches_eb = await self._orchestrator.run_investigation(report_id=lost_earbuds.id)
        _, matches_bt = await self._orchestrator.run_investigation(report_id=lost_bottle.id)

        all_matches = matches_bp + matches_eb + matches_bt

        # Scenario 5: Submit an incorrect ownership claim against the earbuds match and reject it
        claims_seeded = 0
        eb_target_match = next((m for m in matches_eb if m.found_report_id == found_earbuds.id), None)
        if eb_target_match and found_earbuds.verification_questions:
            wrong_claim = await self._claims.submit_claim(
                session_id=session_id,
                payload=ClaimCreateRequest(
                    match_id=eb_target_match.id,
                    claimant_note="Testing incorrect verification answer (Demo Scenario 5).",
                    answers=[
                        {
                            "question_id": found_earbuds.verification_questions[0].question_id,
                            "answer": "ZZ",
                        }
                    ],
                ),
            )
            await self._claims.review_claim(
                claim_id=wrong_claim.id,
                reviewer_session_id=session_id,
                payload=ClaimReviewRequest(
                    decision="reject",
                    review_note="Verification answer did not match engraved initials inside lid.",
                ),
            )
            claims_seeded += 1

        # Scenario 6: Submit verified claim, approve as finder, and confirm full recovery for water bottle
        bt_target_match = next((m for m in matches_bt if m.found_report_id == found_bottle.id), None)
        if bt_target_match and found_bottle.verification_questions:
            good_claim = await self._claims.submit_claim(
                session_id=session_id,
                payload=ClaimCreateRequest(
                    match_id=bt_target_match.id,
                    claimant_note="Verified owner claim for Summit Trail bottle (Demo Scenario 6).",
                    answers=[
                        {
                            "question_id": found_bottle.verification_questions[0].question_id,
                            "answer": "Summit Trail",
                        }
                    ],
                ),
            )
            await self._claims.review_claim(
                claim_id=good_claim.id,
                reviewer_session_id=session_id,
                payload=ClaimReviewRequest(
                    decision="approve",
                    review_note="Sticker detail verified; approved for courtyard pickup.",
                ),
            )
            await self._claims.confirm_recovery(
                claim_id=good_claim.id,
                actor_session_id=session_id,
                payload=ClaimRecoverRequest(handoff_note="Recovered in person at Tech Park Courtyard Reception."),
            )
            claims_seeded += 1

        if sess := await self._repos.sessions.get(session_id):
            await self._repos.sessions.update(sess.model_copy(update={"demo_initialized": True}))

        await self._notifications.record_audit(
            session_id=session_id,
            event_type="demo_initialized",
            summary="Initialized isolated 6-scenario evaluator demo using live scoring pipeline.",
            entity_type="session",
            entity_id=session_id,
        )

        scenario_summary = [
            {
                "scenario": 1,
                "name": "Lost Backpack & Matching Found Backpack",
                "lost_report_id": lost_backpack.id,
                "found_report_id": found_backpack_match.id,
                "computed_score": next(
                    (m.overall_score for m in matches_bp if m.found_report_id == found_backpack_match.id),
                    None,
                ),
            },
            {
                "scenario": 2,
                "name": "Similar Backpack with Contradictory Attributes",
                "found_report_id": found_backpack_contradiction.id,
                "computed_score": next(
                    (m.overall_score for m in matches_bp if m.found_report_id == found_backpack_contradiction.id),
                    None,
                ),
            },
            {
                "scenario": 3,
                "name": "Lost Earbuds & Matching Found Report",
                "lost_report_id": lost_earbuds.id,
                "found_report_id": found_earbuds.id,
                "computed_score": eb_target_match.overall_score if eb_target_match else None,
            },
            {
                "scenario": 4,
                "name": "Incompatible Location & Impossible Timeline Candidate",
                "found_report_id": found_backpack_incompatible.id,
                "computed_score": next(
                    (m.overall_score for m in matches_bp if m.found_report_id == found_backpack_incompatible.id),
                    None,
                ),
            },
            {
                "scenario": 5,
                "name": "Incorrect Ownership Claim (Rejected)",
                "match_id": eb_target_match.id if eb_target_match else None,
            },
            {
                "scenario": 6,
                "name": "Verified & Authorized Recovery Completed",
                "match_id": bt_target_match.id if bt_target_match else None,
                "status": "recovered",
            },
        ]

        return DemoSeedResponse(
            initialized=True,
            session_id=session_id,
            reports_created=len(reports),
            investigations_executed=3,
            matches_computed=len(all_matches),
            claims_seeded=claims_seeded,
            scenario_summary=scenario_summary,
            analysis_mode=inv_bp.analysis_mode,
        )
