"""
Pytest fixtures for AutoScaleML tests.
Uses httpx AsyncClient for async FastAPI testing.
"""
import asyncio
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.services.cache import CacheService
from app.services.model_registry import ModelRegistry
from app.services.rate_limiter import RateLimiter


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_app():
    """Initialize the FastAPI app with test configuration."""
    import os
    os.environ["ENVIRONMENT"] = "development"
    os.environ["REDIS_HOST"] = "localhost"
    os.environ["ENABLE_DOCS"] = "true"
    os.environ["LOG_FORMAT"] = "console"

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver"
    ) as client:
        yield client


@pytest_asyncio.fixture(scope="session")
async def model_registry():
    registry = ModelRegistry()
    await registry.load_all()
    return registry


@pytest_asyncio.fixture
async def mock_cache():
    """In-memory cache mock (no Redis required for unit tests)."""
    cache = CacheService(host="localhost", port=6379, db=15, ttl=60)
    # Don't actually connect — cache.available will be False → graceful fallback
    return cache
