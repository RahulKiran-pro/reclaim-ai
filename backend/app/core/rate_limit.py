"""Rate limiting abstraction supporting both in-memory and Firestore-backed distributed limits."""

from datetime import UTC, datetime, timedelta

from app.core.exceptions import RateLimitError
from app.repositories.base import RateLimitRepository


class RateLimiter:
    """Fixed/sliding counter backed by RateLimitRepository for distributed safety."""

    def __init__(self, repo: RateLimitRepository) -> None:
        self._repo = repo

    async def check_and_increment(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
        error_message: str = "Rate limit exceeded. Please wait before trying again.",
    ) -> int:
        now = datetime.now(UTC)
        reset_at = now + timedelta(seconds=window_seconds)
        count = await self._repo.increment_counter(key=key, now=now, reset_at=reset_at)
        if count > limit:
            raise RateLimitError(error_message)
        return count

    async def get_count(self, key: str) -> int:
        return await self._repo.get_counter(key=key, now=datetime.now(UTC))
