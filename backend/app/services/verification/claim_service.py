"""Secure claim verification, authorization checks, and transactional recovery lifecycle."""

import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ValidationAppError,
)
from app.core.rate_limit import RateLimiter
from app.core.security import sanitize_untrusted_text, verify_verification_answer
from app.models.domain import ClaimRecord, MatchRecord
from app.repositories.base import RepositoryRegistry
from app.schemas.api import (
    ClaimCreateRequest,
    ClaimQuestionEvaluation,
    ClaimRecoverRequest,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimVerifyAttemptRequest,
)
from app.services.notifications.notification_service import NotificationService


class ClaimVerificationService:
    """Enforces verification secret privacy, rate limits, human review, and atomic recovery."""

    def __init__(
        self,
        *,
        repos: RepositoryRegistry,
        rate_limiter: RateLimiter,
        notifications: NotificationService,
        settings: Settings,
    ) -> None:
        self._repos = repos
        self._limiter = rate_limiter
        self._notifications = notifications
        self._settings = settings

    @staticmethod
    def to_response(claim: ClaimRecord, viewer_session_id: str) -> ClaimResponse:
        is_claimant = claim.claimant_session_id == viewer_session_id
        is_finder = claim.finder_session_id == viewer_session_id
        if is_claimant and is_finder:
            role = "owner_and_finder"
        elif is_finder:
            role = "finder"
        else:
            role = "claimant"

        return ClaimResponse(
            id=claim.id,
            match_id=claim.match_id,
            lost_report_id=claim.lost_report_id,
            found_report_id=claim.found_report_id,
            status=claim.status,
            claimant_note=claim.claimant_note,
            attempts_used=claim.attempts_used,
            max_attempts=claim.max_attempts,
            automated_verification_passed=claim.automated_verification_passed,
            question_evaluations=claim.question_evaluations,
            review_note=claim.review_note,
            handoff_note=claim.handoff_note,
            viewer_role=role,
            can_review=(is_finder and claim.status in ("pending", "under_review")),
            can_recover=(is_finder and claim.status == "approved"),
            created_at=claim.created_at,
            updated_at=claim.updated_at,
            reviewed_at=claim.reviewed_at,
            recovered_at=claim.recovered_at,
        )

    async def submit_claim(
        self,
        *,
        session_id: str,
        payload: ClaimCreateRequest,
    ) -> ClaimRecord:
        match: MatchRecord | None = await self._repos.matches.get(payload.match_id)
        if match is None:
            raise NotFoundError("Referenced match was not found.")
        if match.demo_session_id is not None and match.demo_session_id != session_id:
            raise ForbiddenError("Cannot claim a match from another user's isolated demo.")

        lost_report = await self._repos.reports.get(match.lost_report_id)
        found_report = await self._repos.reports.get(match.found_report_id)
        if lost_report is None or found_report is None:
            raise NotFoundError("Underlying lost or found report no longer exists.")
        if found_report.status in ("recovered", "closed"):
            raise ConflictError("This found item is already recovered or closed.")

        # Only the lost-report owner (or demo session owner) can submit a claim on their match.
        if lost_report.owner_session_id != session_id:
            raise ForbiddenError("Only the owner of the lost report can submit an ownership claim.")

        existing = await self._repos.claims.find_active_claim(
            claimant_session_id=session_id,
            found_report_id=found_report.id,
        )
        if existing is not None:
            raise ConflictError("An active claim for this found item already exists.")

        # Rate-limit / brute-force guard keyed by claimant + target found item
        limit_key = f"claim_verify:{session_id}:{found_report.id}"
        current_failures = await self._limiter.get_count(limit_key)
        if current_failures >= self._settings.max_verification_failures_window:
            await self._notifications.notify(
                session_id=found_report.owner_session_id,
                title="Security alert: repeated verification attempts blocked",
                message=(f"Excessive failed verification attempts were blocked on '{found_report.title}'."),
                kind="security_alert",
                related_id=found_report.id,
            )
            raise RateLimitError("Too many failed verification attempts for this item. Try again later.")

        answers_map = {a.question_id: a.answer for a in payload.answers}
        evaluations: list[ClaimQuestionEvaluation] = []
        all_passed = True

        if found_report.verification_questions:
            for q in found_report.verification_questions:
                if q.question_id not in answers_map:
                    raise ValidationAppError(f"Verification answer is required for question: {q.prompt}")
                matched = verify_verification_answer(answers_map[q.question_id], q.answer_hash)
                if not matched:
                    all_passed = False
                evaluations.append(
                    ClaimQuestionEvaluation(
                        question_id=q.question_id,
                        prompt=q.prompt,
                        matched=matched,
                    )
                )
        else:
            all_passed = False

        if found_report.verification_questions and not all_passed:
            attempts = await self._limiter.check_and_increment(
                key=limit_key,
                limit=self._settings.max_verification_failures_window,
                window_seconds=self._settings.verification_lockout_seconds,
                error_message="Verification attempt limit exceeded.",
            )
            await self._notifications.record_audit(
                session_id=found_report.owner_session_id,
                event_type="verification_failed",
                summary=f"Failed ownership verification attempt #{attempts} on '{found_report.title}'.",
                entity_type="report",
                entity_id=found_report.id,
            )
            if attempts >= 3:
                await self._notifications.notify(
                    session_id=found_report.owner_session_id,
                    title="Suspicious verification attempts detected",
                    message=(f"{attempts} failed verification attempts occurred on '{found_report.title}'."),
                    kind="security_alert",
                    related_id=found_report.id,
                )

        now = datetime.now(UTC)
        claim = ClaimRecord(
            id=f"claim_{uuid.uuid4().hex[:16]}",
            demo_session_id=found_report.demo_session_id,
            match_id=match.id,
            lost_report_id=lost_report.id,
            found_report_id=found_report.id,
            claimant_session_id=session_id,
            finder_session_id=found_report.owner_session_id,
            status="under_review",
            claimant_note=sanitize_untrusted_text(payload.claimant_note, max_length=1000),
            attempts_used=1,
            max_attempts=self._settings.max_verification_attempts_per_claim,
            automated_verification_passed=all_passed,
            question_evaluations=evaluations,
            created_at=now,
            updated_at=now,
        )
        await self._repos.claims.create(claim)

        # Update match status to claimed, awaiting authorized human review (never auto-approve!)
        await self._repos.matches.upsert(match.model_copy(update={"status": "claimed", "updated_at": now}))

        await self._notifications.notify(
            session_id=found_report.owner_session_id,
            title="New ownership claim requires your review",
            message=(
                f"A claim was submitted for '{found_report.title}'. "
                f"Automated answer check: {'passed' if all_passed else 'did not match'}. "
                "Human authorization is required before recovery."
            ),
            kind="claim_submitted",
            related_id=claim.id,
        )
        await self._notifications.record_audit(
            session_id=session_id,
            event_type="claim_submitted",
            summary=f"Submitted ownership claim {claim.id} (automated_check={all_passed}).",
            entity_type="claim",
            entity_id=claim.id,
        )
        return claim

    async def review_claim(
        self,
        *,
        claim_id: str,
        reviewer_session_id: str,
        payload: ClaimReviewRequest,
    ) -> ClaimRecord:
        claim = await self._repos.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        if claim.finder_session_id != reviewer_session_id:
            raise ForbiddenError("Only the authorized finder can review this ownership claim.")
        if claim.status not in ("pending", "under_review"):
            raise ConflictError(f"Claim cannot be reviewed from status '{claim.status}'.")

        new_status = "approved" if payload.decision == "approve" else "rejected"
        now = datetime.now(UTC)
        updated = await self._repos.claims.transition_review(
            claim_id=claim_id,
            expected_statuses={"pending", "under_review"},
            new_status=new_status,
            review_note=sanitize_untrusted_text(payload.review_note, max_length=600),
            reviewed_at=now,
        )
        if updated is None:
            raise ConflictError("Claim state changed concurrently; review aborted.")

        await self._notifications.notify(
            session_id=updated.claimant_session_id,
            title=f"Ownership claim {new_status}",
            message=(
                f"The finder marked your claim {new_status}."
                + (" Proceed with safe handoff confirmation." if new_status == "approved" else "")
            ),
            kind="claim_reviewed",
            related_id=updated.id,
        )
        await self._notifications.record_audit(
            session_id=reviewer_session_id,
            event_type=f"claim_{new_status}",
            summary=f"Authorized finder {new_status} claim {updated.id}.",
            entity_type="claim",
            entity_id=updated.id,
        )
        return updated

    async def confirm_recovery(
        self,
        *,
        claim_id: str,
        actor_session_id: str,
        payload: ClaimRecoverRequest,
    ) -> ClaimRecord:
        claim = await self._repos.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        if claim.finder_session_id != actor_session_id:
            raise ForbiddenError("Only the authorized finder can confirm item handoff and recovery.")
        if claim.status != "approved":
            raise ConflictError("Claim must be human-approved before confirming item recovery.")

        now = datetime.now(UTC)
        recovered = await self._repos.claims.transition_recover_transaction(
            claim_id=claim_id,
            handoff_note=sanitize_untrusted_text(payload.handoff_note, max_length=600),
            recovered_at=now,
        )
        if recovered is None:
            raise ConflictError("Recovery transition failed due to concurrent state change.")

        for target_session in {recovered.claimant_session_id, recovered.finder_session_id}:
            await self._notifications.notify(
                session_id=target_session,
                title="Item recovered",
                message=f"Claim {recovered.id} completed and both reports were marked recovered.",
                kind="item_recovered",
                related_id=recovered.id,
            )
        await self._notifications.record_audit(
            session_id=actor_session_id,
            event_type="item_recovered",
            summary=f"Confirmed recovery for claim {recovered.id}.",
            entity_type="claim",
            entity_id=recovered.id,
        )
        return recovered

    async def retry_verification(
        self,
        *,
        claim_id: str,
        session_id: str,
        payload: ClaimVerifyAttemptRequest,
    ) -> ClaimRecord:
        claim = await self._repos.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        if claim.claimant_session_id != session_id:
            raise ForbiddenError("Only the claimant can retry verification on their claim.")
        if claim.status not in ("pending", "under_review"):
            raise ConflictError(f"Cannot verify claim in status '{claim.status}'.")
        if claim.automated_verification_passed:
            raise ConflictError("Verification has already passed for this claim.")
        if claim.attempts_used >= claim.max_attempts:
            raise RateLimitError("Maximum verification attempts reached for this claim.")

        found_report = await self._repos.reports.get(claim.found_report_id)
        if found_report is None:
            raise NotFoundError("Target found report no longer exists.")

        limit_key = f"claim_verify:{session_id}:{found_report.id}"
        current_failures = await self._limiter.get_count(limit_key)
        if current_failures >= self._settings.max_verification_failures_window:
            raise RateLimitError("Too many failed verification attempts for this item. Try again later.")

        answers_map = {a.question_id: a.answer for a in payload.answers}
        evaluations: list[ClaimQuestionEvaluation] = []
        all_passed = True
        for q in found_report.verification_questions:
            if q.question_id not in answers_map:
                raise ValidationAppError(f"Verification answer is required for question: {q.prompt}")
            matched = verify_verification_answer(answers_map[q.question_id], q.answer_hash)
            if not matched:
                all_passed = False
            evaluations.append(
                ClaimQuestionEvaluation(
                    question_id=q.question_id,
                    prompt=q.prompt,
                    matched=matched,
                )
            )

        if found_report.verification_questions and not all_passed:
            attempts = await self._limiter.check_and_increment(
                key=limit_key,
                limit=self._settings.max_verification_failures_window,
                window_seconds=self._settings.verification_lockout_seconds,
                error_message="Verification attempt limit exceeded.",
            )
            if attempts >= 3:
                await self._notifications.notify(
                    session_id=found_report.owner_session_id,
                    title="Suspicious verification attempts detected",
                    message=(f"{attempts} failed verification attempts occurred on '{found_report.title}'."),
                    kind="security_alert",
                    related_id=found_report.id,
                )

        updated = claim.model_copy(
            update={
                "attempts_used": claim.attempts_used + 1,
                "automated_verification_passed": all_passed,
                "question_evaluations": evaluations,
                "updated_at": datetime.now(UTC),
            }
        )
        await self._repos.claims.update_attempt(updated)
        return updated
