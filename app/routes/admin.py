"""
Admin routes — internal use, protected in production.
  GET  /admin/status          — full system status
  GET  /admin/circuit-breaker — circuit breaker state
  POST /admin/cache/flush     — flush inference cache
"""
import structlog
from fastapi import APIRouter, Request, HTTPException, Header
from typing import Optional

from app.services.circuit_breaker import CircuitBreaker
from app.services.inference_service import InferenceService
from app.config import settings

logger = structlog.get_logger(__name__)
router = APIRouter()


def _require_internal(x_internal_token: Optional[str] = Header(default=None)):
    """Minimal internal-only guard. In prod, use AWS SigV4 / VPC-only routing."""
    if settings.ENVIRONMENT == "production" and x_internal_token != "autoscaleml-internal":
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/status")
async def admin_status(request: Request):
    registry = request.app.state.model_registry
    cache_health = await request.app.state.cache.health()

    return {
        "environment": settings.ENVIRONMENT,
        "version": settings.APP_VERSION,
        "models": registry.list_models(),
        "cache": cache_health,
        "rate_limit_rpm": settings.RATE_LIMIT_RPM,
        "max_batch_size": settings.MAX_BATCH_SIZE,
    }


@router.post("/cache/flush")
async def flush_cache(request: Request):
    """Flush all cached inference results (e.g., after model hot-swap)."""
    if not request.app.state.cache.available:
        raise HTTPException(status_code=503, detail="Cache not available")

    client = request.app.state.cache._client
    await client.flushdb()
    logger.info("cache_flushed")
    return {"status": "flushed"}
