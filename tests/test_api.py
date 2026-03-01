"""
Integration tests for FastAPI endpoints.
Tests inference, validation, health, and error paths.
"""
import pytest
import pytest_asyncio
import asyncio
import os
from httpx import AsyncClient, ASGITransport

# Configure test environment before importing app
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("ENABLE_DOCS", "true")
os.environ.setdefault("LOG_FORMAT", "console")
os.environ.setdefault("LOG_LEVEL", "WARNING")

from app.main import app


@pytest_asyncio.fixture(scope="module")
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as c:
        yield c


@pytest.mark.asyncio
class TestHealthEndpoints:

    async def test_liveness(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "uptime_seconds" in body

    async def test_readiness(self, client):
        resp = await client.get("/health/ready")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"

    async def test_deep_health(self, client):
        resp = await client.get("/health/live")
        assert resp.status_code == 200
        body = resp.json()
        assert "subsystems" in body
        assert "system" in body


@pytest.mark.asyncio
class TestInferenceEndpoint:

    async def test_single_text(self, client):
        resp = await client.post("/v1/predict", json={
            "texts": ["I love this product, it is amazing!"]
        })
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["predictions"]) == 1
        pred = body["predictions"][0]
        assert pred["label"] in ["positive", "negative", "neutral"]
        assert 0 <= pred["confidence"] <= 1
        assert "probabilities" in pred

    async def test_batch_inference(self, client):
        texts = [
            "Fantastic experience!",
            "Terrible product, very disappointed.",
            "Average quality, meets expectations.",
            "Outstanding service and support!",
        ]
        resp = await client.post("/v1/predict", json={"texts": texts})
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["predictions"]) == len(texts)
        assert body["batch_size"] == len(texts)
        assert "latency_ms" in body
        assert "model" in body

    async def test_response_includes_request_id(self, client):
        resp = await client.post("/v1/predict", json={"texts": ["test"]})
        assert "X-Request-ID" in resp.headers

    async def test_response_time_header(self, client):
        resp = await client.post("/v1/predict", json={"texts": ["test"]})
        assert "X-Response-Time" in resp.headers

    async def test_cache_disabled(self, client):
        resp = await client.post("/v1/predict", json={
            "texts": ["test text for no cache"],
            "use_cache": False
        })
        assert resp.status_code == 200

    async def test_model_selection(self, client):
        resp = await client.post("/v1/predict", json={
            "texts": ["test"],
            "model": "sentiment_v1"
        })
        assert resp.status_code == 200

    async def test_unknown_model(self, client):
        resp = await client.post("/v1/predict", json={
            "texts": ["test"],
            "model": "nonexistent_model_xyz"
        })
        assert resp.status_code == 404

    async def test_empty_texts_rejected(self, client):
        resp = await client.post("/v1/predict", json={"texts": []})
        assert resp.status_code == 422

    async def test_empty_string_rejected(self, client):
        resp = await client.post("/v1/predict", json={"texts": ["   "]})
        assert resp.status_code == 422

    async def test_missing_texts_field(self, client):
        resp = await client.post("/v1/predict", json={"model": "sentiment_v1"})
        assert resp.status_code == 422

    async def test_too_long_text_rejected(self, client):
        long_text = "x" * 10_001
        resp = await client.post("/v1/predict", json={"texts": [long_text]})
        assert resp.status_code == 422

    async def test_over_max_batch_size_rejected(self, client):
        texts = ["text"] * 65  # MAX_BATCH_SIZE = 64
        resp = await client.post("/v1/predict", json={"texts": texts})
        assert resp.status_code == 422

    async def test_probabilities_sum_to_one(self, client):
        resp = await client.post("/v1/predict", json={"texts": ["great product"]})
        assert resp.status_code == 200
        probs = resp.json()["predictions"][0]["probabilities"]
        assert abs(sum(probs.values()) - 1.0) < 0.01

    async def test_text_whitespace_stripped(self, client):
        """Leading/trailing whitespace should be stripped, not rejected."""
        resp = await client.post("/v1/predict", json={
            "texts": ["  This is a great product!  "]
        })
        assert resp.status_code == 200


@pytest.mark.asyncio
class TestModelsEndpoint:

    async def test_list_models(self, client):
        resp = await client.get("/v1/models")
        assert resp.status_code == 200
        body = resp.json()
        assert "models" in body
        assert "sentiment_v1" in body["models"]


@pytest.mark.asyncio
class TestMetricsEndpoint:

    async def test_metrics_exposed(self, client):
        resp = await client.get("/metrics")
        assert resp.status_code == 200
        assert "autoscaleml_http_requests_total" in resp.text
        assert "autoscaleml_inference_duration_seconds" in resp.text


@pytest.mark.asyncio
class TestConcurrency:

    async def test_concurrent_requests(self, client):
        """Verify API handles 50 concurrent requests correctly."""
        async def single_request():
            return await client.post("/v1/predict", json={
                "texts": ["Concurrent request test text"]
            })

        tasks = [single_request() for _ in range(50)]
        responses = await asyncio.gather(*tasks)

        success = sum(1 for r in responses if r.status_code == 200)
        assert success == 50, f"Only {success}/50 concurrent requests succeeded"
