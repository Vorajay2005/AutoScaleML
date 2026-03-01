"""
Inference routes — /v1/predict endpoint.
Handles single and batch inference with full validation,
rate limiting, and structured error responses.
"""
import time
from typing import List, Optional

import structlog
from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator

from app.services.inference_service import InferenceService
from app.services.circuit_breaker import CircuitBreakerOpen
from app.config import settings

logger = structlog.get_logger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PredictionRequest(BaseModel):
    texts: List[str] = Field(
        ...,
        min_items=1,
        max_items=64,
        description="List of texts to classify (1–64 items per request)",
        example=["I love this product!", "This is terrible."],
    )
    model: Optional[str] = Field(
        default=None,
        description="Model name to use. Defaults to active model.",
        example="sentiment_v1",
    )
    use_cache: bool = Field(
        default=True,
        description="Whether to use cached results for identical inputs.",
    )

    @validator("texts", each_item=True)
    def validate_text_length(cls, v):
        if not v or not v.strip():
            raise ValueError("Text items must not be empty.")
        if len(v) > 10_000:
            raise ValueError("Each text must be ≤ 10,000 characters.")
        return v.strip()


class PredictionItem(BaseModel):
    label: str
    confidence: float
    probabilities: dict


class PredictionResponse(BaseModel):
    predictions: List[PredictionItem]
    model: str
    latency_ms: float
    batch_size: int
    cache_hits: int
    cache_misses: int
    request_id: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Dependency: InferenceService from app state
# ---------------------------------------------------------------------------

def get_inference_service(request: Request) -> InferenceService:
    registry = request.app.state.model_registry
    cache = request.app.state.cache
    # InferenceService is lightweight; could also be stored on app.state
    return InferenceService(registry=registry, cache=cache)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post(
    "/predict",
    response_model=PredictionResponse,
    summary="Batch ML inference",
    description=(
        "Submit 1–64 text samples for sentiment classification. "
        "Results are cached by content hash for 5 minutes."
    ),
    responses={
        200: {"description": "Successful inference"},
        422: {"description": "Validation error"},
        429: {"description": "Rate limit exceeded"},
        503: {"description": "Circuit breaker open — model temporarily unavailable"},
    },
)
async def predict(
    body: PredictionRequest,
    request: Request,
    svc: InferenceService = Depends(get_inference_service),
):
    request_id = getattr(request.state, "request_id", None)

    # Rate limiting
    client_ip = request.client.host if request.client else "unknown"
    allowed, rl_headers = await request.app.state.rate_limiter.is_allowed(client_ip)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content=ErrorResponse(
                error="RateLimitExceeded",
                detail=f"Too many requests. Limit: {settings.RATE_LIMIT_RPM} req/min.",
                request_id=request_id,
            ).dict(),
            headers=rl_headers,
        )

    # Batch size guard
    if len(body.texts) > settings.MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=422,
            detail=f"Batch size {len(body.texts)} exceeds maximum of {settings.MAX_BATCH_SIZE}.",
        )

    try:
        result = await svc.predict(
            texts=body.texts,
            model_name=body.model,
            use_cache=body.use_cache,
        )
    except CircuitBreakerOpen as e:
        logger.warning("circuit_breaker_rejected", request_id=request_id)
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error="ServiceUnavailable",
                detail=str(e),
                request_id=request_id,
            ).dict(),
            headers={"Retry-After": str(settings.CIRCUIT_BREAKER_RECOVERY_TIMEOUT)},
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("prediction_error", error=str(e), request_id=request_id)
        raise HTTPException(status_code=500, detail="Internal inference error.")

    response = PredictionResponse(
        predictions=[PredictionItem(**p) for p in result["predictions"]],
        model=result["model"],
        latency_ms=result["latency_ms"],
        batch_size=result["batch_size"],
        cache_hits=result["cache_hits"],
        cache_misses=result["cache_misses"],
        request_id=request_id,
    )
    return response


@router.get("/models", summary="List available models")
async def list_models(request: Request):
    registry = request.app.state.model_registry
    return {"models": registry.list_models()}
