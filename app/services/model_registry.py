"""
Model Registry — manages multiple versioned models.
In production, model artifacts are pulled from S3 / MLflow on startup.
"""
import asyncio
from typing import Dict, Optional
import structlog

from app.model.sentiment_model import SentimentModel
from app.config import settings

logger = structlog.get_logger(__name__)


class ModelRegistry:
    """
    Central registry for all loaded ML models.
    Thread-safe — models are loaded once at startup and read-only at inference.
    """

    def __init__(self):
        self._models: Dict[str, SentimentModel] = {}
        self._default: str = settings.DEFAULT_MODEL

    async def load_all(self) -> None:
        """Load all registered models concurrently at startup."""
        loop = asyncio.get_event_loop()
        # Run CPU-bound model loading in thread pool
        await loop.run_in_executor(None, self._load_models_sync)

    def _load_models_sync(self) -> None:
        """Synchronous model loading (runs in executor)."""
        models_to_load = {
            "sentiment_v1": SentimentModel(),
        }
        for name, model in models_to_load.items():
            try:
                model.load()
                self._models[name] = model
                logger.info("model_registered", name=name)
            except Exception as e:
                logger.error("model_load_failed", name=name, error=str(e))
                raise

    def get(self, name: Optional[str] = None) -> SentimentModel:
        """Retrieve a model by name, falling back to default."""
        key = name or self._default
        if key not in self._models:
            raise KeyError(f"Model '{key}' not found in registry. Available: {list(self._models)}")
        return self._models[key]

    def list_models(self) -> Dict[str, dict]:
        return {name: model.model_info() for name, model in self._models.items()}

    @property
    def default_model_name(self) -> str:
        return self._default
