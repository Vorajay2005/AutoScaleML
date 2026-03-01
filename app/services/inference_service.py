"""
Inference Service — orchestrates:
  - Cache lookup (Redis)
  - Circuit breaker protection
  - Batch inference (thread pool)
  - Result caching
  - Retry logic
"""
import asyncio
import time
from typing import List, Optional, Dict, Any
import structlog

from app.services.cache import CacheService
from app.services.circuit_breaker import CircuitBreaker, CircuitBreakerOpen
from app.services.model_registry import ModelRegistry
from app.model.sentiment_model import SentimentModel
from app.utils.metrics import (
    INFERENCE_LATENCY,
    CACHE_HITS,
    CACHE_MISSES,
    BATCH_SIZE_HISTOGRAM,
)
from app.config import settings

logger = structlog.get_logger(__name__)


class InferenceService:
    def __init__(self, registry: ModelRegistry, cache: CacheService):
        self._registry = registry
        self._cache = cache
        self._circuit_breaker = CircuitBreaker(
            name="inference",
            failure_threshold=settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD,
            recovery_timeout=settings.CIRCUIT_BREAKER_RECOVERY_TIMEOUT,
        )
        self._executor_semaphore = asyncio.Semaphore(settings.WORKERS * 4)

    async def predict(
        self,
        texts: List[str],
        model_name: Optional[str] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        """
        Run inference on a batch of texts.
        Checks cache first; runs model for misses; caches results.
        """
        start = time.perf_counter()
        model: SentimentModel = self._registry.get(model_name)
        BATCH_SIZE_HISTOGRAM.observe(len(texts))

        # --- Cache check ---
        cached_results = {}
        uncached_texts = []
        uncached_indices = []

        if use_cache and self._cache.available:
            for idx, text in enumerate(texts):
                key = model.cache_key(text)
                cached = await self._cache.get(key)
                if cached is not None:
                    cached_results[idx] = cached
                    CACHE_HITS.inc()
                else:
                    uncached_texts.append(text)
                    uncached_indices.append(idx)
                    CACHE_MISSES.inc()
        else:
            uncached_texts = texts
            uncached_indices = list(range(len(texts)))

        # --- Inference for cache misses ---
        fresh_results = []
        if uncached_texts:
            fresh_results = await self._run_inference(model, uncached_texts)

            # Store in cache
            if use_cache and self._cache.available:
                for text, result in zip(uncached_texts, fresh_results):
                    await self._cache.set(model.cache_key(text), result)

        # --- Merge results in original order ---
        final_results: List[Any] = [None] * len(texts)
        for idx, result in cached_results.items():
            final_results[idx] = result
        for original_idx, result in zip(uncached_indices, fresh_results):
            final_results[original_idx] = result

        latency = time.perf_counter() - start
        INFERENCE_LATENCY.observe(latency)

        return {
            "predictions": final_results,
            "model": model.version,
            "latency_ms": round(latency * 1000, 2),
            "batch_size": len(texts),
            "cache_hits": len(cached_results),
            "cache_misses": len(uncached_texts),
        }

    async def _run_inference(
        self,
        model: SentimentModel,
        texts: List[str],
        max_retries: int = 2,
    ) -> List[Dict[str, Any]]:
        """Run inference through circuit breaker with retry logic."""
        for attempt in range(max_retries + 1):
            try:
                async with self._executor_semaphore:
                    results = await self._circuit_breaker.call(
                        model.predict_batch, texts
                    )
                return results
            except CircuitBreakerOpen:
                raise
            except Exception as exc:
                if attempt == max_retries:
                    logger.error(
                        "inference_failed_after_retries",
                        attempts=attempt + 1,
                        error=str(exc),
                    )
                    raise
                wait = 0.1 * (2 ** attempt)  # Exponential backoff: 0.1s, 0.2s
                logger.warning(
                    "inference_retry",
                    attempt=attempt + 1,
                    wait=wait,
                    error=str(exc),
                )
                await asyncio.sleep(wait)

    def circuit_breaker_status(self) -> dict:
        return self._circuit_breaker.status()
