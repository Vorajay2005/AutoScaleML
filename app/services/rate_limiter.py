"""
Token-bucket rate limiter backed by Redis.
Falls back to in-memory tracking if Redis is unavailable.
"""
import time
from collections import defaultdict
from typing import Tuple
import structlog

from app.services.cache import CacheService

logger = structlog.get_logger(__name__)


class RateLimiter:
    def __init__(self, cache: CacheService, requests_per_minute: int):
        self._cache = cache
        self._rpm = requests_per_minute
        # In-memory fallback (per-process, not distributed)
        self._mem_counts: dict = defaultdict(lambda: {"count": 0, "reset_at": 0.0})

    async def is_allowed(self, client_id: str) -> Tuple[bool, dict]:
        """
        Returns (allowed: bool, headers: dict) with rate limit info.
        Uses Redis sliding-window counter when available.
        """
        key = f"rl:{client_id}"

        if self._cache.available:
            count = await self._cache.incr(key, ttl=60)
        else:
            # In-memory fallback
            now = time.time()
            record = self._mem_counts[client_id]
            if now > record["reset_at"]:
                record["count"] = 0
                record["reset_at"] = now + 60
            record["count"] += 1
            count = record["count"]

        allowed = count <= self._rpm
        remaining = max(0, self._rpm - count)

        if not allowed:
            logger.warning("rate_limit_exceeded", client=client_id, count=count, limit=self._rpm)

        headers = {
            "X-RateLimit-Limit": str(self._rpm),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Window": "60s",
        }
        return allowed, headers
