"""Daily token budgets, shared by every gateway replica through Redis."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis

KEEP_SECONDS = 2 * 24 * 3600


@dataclass(frozen=True)
class Reservation:
    key: str
    tokens: int


def _now() -> datetime:
    return datetime.now(UTC)


def seconds_until_reset() -> int:
    now = _now()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((midnight - now).total_seconds()))


class Budget:
    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _key(team: str) -> str:
        return f"tokens:{team}:{_now():%Y-%m-%d}"

    async def used(self, team: str) -> int:
        return int(await self.redis.get(self._key(team)) or 0)

    async def reserve(self, team: str, tokens: int, limit: int) -> Reservation | None:
        """Takes the tokens before the call, or returns None when they do not fit.

        INCRBY is atomic, so parallel requests on different replicas cannot all spend the
        same remaining tokens. A refused request puts its tokens back.
        """
        key = self._key(team)
        async with self.redis.pipeline(transaction=True) as pipe:
            total, _ = await pipe.incrby(key, tokens).expire(key, KEEP_SECONDS).execute()
        if total > limit:
            await self.redis.decrby(key, tokens)
            return None
        return Reservation(key, tokens)

    async def settle(self, reservation: Reservation, actual: int) -> None:
        """Replaces the estimate with what the provider really counted."""
        await self.redis.incrby(reservation.key, actual - reservation.tokens)
