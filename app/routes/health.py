"""
Health check routes.
  GET /health       — liveness probe (Kubernetes/ECS)
  GET /health/ready — readiness probe (traffic routing)
  GET /health/live  — deep health with dependency status
"""
import time
import psutil
import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = structlog.get_logger(__name__)
router = APIRouter()

_startup_time = time.time()


@router.get("/health", summary="Liveness probe")
async def liveness():
    """ECS/EKS liveness probe — returns 200 if process is alive."""
    return {"status": "ok", "uptime_seconds": round(time.time() - _startup_time, 1)}


@router.get("/health/ready", summary="Readiness probe")
async def readiness(request: Request):
    """
    Readiness probe — returns 200 only when all dependencies are up.
    ECS will only route traffic to tasks passing this check.
    """
    try:
        registry = request.app.state.model_registry
        models_loaded = len(registry.list_models()) > 0
    except Exception:
        models_loaded = False

    if not models_loaded:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "models_not_loaded"},
        )

    return {"status": "ready"}


@router.get("/health/live", summary="Deep health check")
async def deep_health(request: Request):
    """
    Deep health — checks all subsystems.
    Used by monitoring dashboards, not load balancer probes.
    """
    # Cache health
    cache_health = await request.app.state.cache.health()

    # Model health
    try:
        registry = request.app.state.model_registry
        models = registry.list_models()
        model_status = "healthy"
    except Exception as e:
        models = {}
        model_status = f"error: {e}"

    # System metrics
    mem = psutil.virtual_memory()
    cpu_percent = psutil.cpu_percent(interval=0.1)

    return {
        "status": "healthy",
        "uptime_seconds": round(time.time() - _startup_time, 1),
        "subsystems": {
            "cache": cache_health,
            "models": {"status": model_status, "loaded": list(models.keys())},
        },
        "system": {
            "cpu_percent": cpu_percent,
            "memory_percent": mem.percent,
            "memory_available_mb": round(mem.available / 1e6, 1),
        },
    }
