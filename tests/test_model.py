"""
Unit tests for the SentimentModel.
Verifies batch inference, caching keys, edge cases.
"""
import pytest
from app.model.sentiment_model import SentimentModel, LABELS


@pytest.fixture(scope="module")
def model():
    m = SentimentModel()
    m.load()
    return m


class TestSentimentModel:

    def test_model_loads(self, model):
        assert model.is_loaded

    def test_single_positive(self, model):
        results = model.predict_batch(["This product is absolutely amazing!"])
        assert len(results) == 1
        r = results[0]
        assert r["label"] == "positive"
        assert r["confidence"] > 0.5
        assert set(r["probabilities"].keys()) == {"negative", "neutral", "positive"}

    def test_single_negative(self, model):
        results = model.predict_batch(["This is terrible and a complete waste of money."])
        assert len(results) == 1
        assert results[0]["label"] == "negative"

    def test_single_neutral(self, model):
        results = model.predict_batch(["The product arrived on time as expected."])
        assert len(results) == 1
        assert results[0]["label"] in LABELS

    def test_batch_inference(self, model):
        texts = [
            "I love this product!",
            "Terrible quality, very disappointed.",
            "Average, nothing special.",
            "Outstanding performance and value!",
            "Would not recommend to anyone.",
        ]
        results = model.predict_batch(texts)
        assert len(results) == len(texts)
        for r in results:
            assert r["label"] in LABELS
            assert 0.0 <= r["confidence"] <= 1.0
            assert abs(sum(r["probabilities"].values()) - 1.0) < 0.01  # Probabilities sum to ~1

    def test_max_batch_size(self, model):
        texts = ["Some review text"] * 64
        results = model.predict_batch(texts)
        assert len(results) == 64

    def test_cache_key_deterministic(self, model):
        text = "Hello world test"
        key1 = SentimentModel.cache_key(text)
        key2 = SentimentModel.cache_key(text)
        assert key1 == key2

    def test_cache_key_unique(self, model):
        key1 = SentimentModel.cache_key("text one")
        key2 = SentimentModel.cache_key("text two")
        assert key1 != key2

    def test_model_info(self, model):
        info = model.model_info()
        assert "version" in info
        assert "labels" in info
        assert info["version"] == "sentiment_v1"

    def test_probabilities_sum_to_one(self, model):
        texts = ["Great product!", "Terrible!", "Okay."]
        results = model.predict_batch(texts)
        for r in results:
            total = sum(r["probabilities"].values())
            assert abs(total - 1.0) < 0.001

    def test_unloaded_model_raises(self):
        m = SentimentModel()
        with pytest.raises(RuntimeError, match="not loaded"):
            m.predict_batch(["test"])
