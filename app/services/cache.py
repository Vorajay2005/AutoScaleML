"""
Redis-backed async cache service.
Used for:
  - Inference result caching (reduce duplicate computation)
  - Rate limiter state
  - Circuit breaker counters
"""
import json
from typing import Any, Optional
import structlog
import redis.asyncio as aioredis

logger = structlog.get_logger(__name__)


class CacheService:
    def __init__(self, host: str, port: int, db: int, ttl: int, password: str = ""):
        self._host = host
        self._port = port
        self._db = db
        self._ttl = ttl
        self._password = password or None
        self._client: Optional[aioredis.Redis] = None

    async def connect(self) -> None:
        try:
            self._client = aioredis.Redis(
                host=self._host,
                port=self._port,
                db=self._db,
                password=self._password,
                decode_responses=True,
                socket_connect_timeout=3,
                socket_timeout=3,
                retry_on_timeout=True,
                health_check_interval=30,
            )
            await self._client.ping()
            logger.info("redis_connected", host=self._host, port=self._port)
        except Exception as e:
            logger.warning("redis_unavailable", error=str(e), detail="Cache disabled; continuing without Redis")
            self._client = None

    async def disconnect(self) -> None:
        if self._client:
            await self._client.aclose()

    @property
    def available(self) -> bool:
        return self._client is not None

    async def get(self, key: str) -> Optional[Any]:
        if not self._client:
            return None
        try:
            raw = await self._client.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as e:
            logger.warning("cache_get_error", key=key, error=str(e))
            return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        if not self._client:
            return
        try:
            await self._client.setex(
                name=key,
                time=ttl or self._ttl,
                value=json.dumps(value),
            )
        except Exception as e:
            logger.warning("cache_set_error", key=key, error=str(e))

    async def delete(self, key: str) -> None:
        if not self._client:
            return
        try:
            await self._client.delete(key)
        except Exception as e:
            logger.warning("cache_delete_error", key=key, error=str(e))

    async def incr(self, key: str, ttl: int = 60) -> int:
        """Atomic increment (used for rate limiting)."""
        if not self._client:
            return 0
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, ttl)
            results = await pipe.execute()
            return results[0]
        except Exception as e:
            logger.warning("cache_incr_error", key=key, error=str(e))
            return 0

    async def health(self) -> dict:
        if not self._client:
            return {"status": "unavailable"}
        try:
            await self._client.ping()
            info = await self._client.info("server")
            return {
                "status": "healthy",
                "redis_version": info.get("redis_version"),
                "connected_clients": info.get("connected_clients"),
            }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
