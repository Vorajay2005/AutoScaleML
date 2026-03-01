"""
AutoScaleML - Production-Grade ML Inference Platform
Main application entry point
"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

from app.routes import inference, health, admin
from app.services.model_registry import ModelRegistry
from app.services.cache import CacheService
from app.services.rate_limiter import RateLimiter
from app.utils.logging import configure_logging
from app.utils.metrics import (
    REQUEST_COUNT,
    REQUEST_LATENCY,
    ACTIVE_REQUESTS,
    MODEL_LOAD_TIME,
)
from app.config import settings

configure_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    logger.info("Starting AutoScaleML inference platform", version=settings.APP_VERSION)

    # Initialize model registry (loads all models)
    start = time.perf_counter()
    app.state.model_registry = ModelRegistry()
    await app.state.model_registry.load_all()
    load_time = time.perf_counter() - start
    MODEL_LOAD_TIME.set(load_time)
    logger.info("Models loaded", load_time_seconds=round(load_time, 3))

    # Initialize Redis cache
    app.state.cache = CacheService(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        db=settings.REDIS_DB,
        ttl=settings.CACHE_TTL_SECONDS,
    )
    await app.state.cache.connect()
    logger.info("Cache service connected", host=settings.REDIS_HOST)

    # Initialize rate limiter
    app.state.rate_limiter = RateLimiter(
        cache=app.state.cache,
        requests_per_minute=settings.RATE_LIMIT_RPM,
    )

    logger.info("AutoScaleML platform ready", workers=settings.WORKERS)
    yield

    # Shutdown
    logger.info("Shutting down AutoScaleML platform")
    await app.state.cache.disconnect()
    logger.info("Shutdown complete")


app = FastAPI(
    title="AutoScaleML",
    description="Production-grade ML inference platform with auto-scaling",
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_DOCS else None,
    lifespan=lifespan,
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    """Attach request ID, track metrics, structured logging per request."""
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    request.state.start_time = time.perf_counter()

    # Bind request context to logger
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        client_ip=request.client.host if request.client else "unknown",
    )

    ACTIVE_REQUESTS.inc()
    try:
        response = await call_next(request)
        latency = time.perf_counter() - request.state.start_time

        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status=str(response.status_code),
        ).inc()
        REQUEST_LATENCY.labels(
            method=request.method,
            endpoint=request.url.path,
        ).observe(latency)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{latency:.4f}s"

        logger.info(
            "request_completed",
            status_code=response.status_code,
            latency_ms=round(latency * 1000, 2),
        )
        return response
    except Exception as exc:
        latency = time.perf_counter() - request.state.start_time
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status="500",
        ).inc()
        logger.error("request_failed", error=str(exc), latency_ms=round(latency * 1000, 2))
        raise
    finally:
        ACTIVE_REQUESTS.dec()


# Routers
app.include_router(health.router, tags=["health"])
app.include_router(inference.router, prefix="/v1", tags=["inference"])
app.include_router(admin.router, prefix="/admin", tags=["admin"])


@app.get("/metrics", include_in_schema=False)
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
