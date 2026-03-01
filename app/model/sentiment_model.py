"""
Production sentiment classifier.

Architecture:
  - TF-IDF vectorizer (fast, CPU-friendly, deterministic)
  - Logistic Regression with calibrated probabilities
  - Trained on synthetic data; swap `train()` for real corpus in production.

Design for real ML:
  - Model artifacts serialized via joblib
  - Versioned artifact path (swap for S3 in prod)
  - Thread-safe: sklearn predict is GIL-safe for read-only inference
  - Batch-first interface for throughput
"""
import os
import time
import hashlib
import joblib
import numpy as np
from pathlib import Path
from typing import List, Dict, Any

import structlog
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.calibration import CalibratedClassifierCV

logger = structlog.get_logger(__name__)

ARTIFACT_DIR = Path(os.getenv("MODEL_PATH", "app/model/artifacts"))
MODEL_FILE = ARTIFACT_DIR / "sentiment_v1.joblib"

LABELS = ["negative", "neutral", "positive"]

# ---------------------------------------------------------------------------
# Training data (synthetic — replace with real corpus via S3/MLflow)
# ---------------------------------------------------------------------------
TRAINING_DATA = [
    # Positive
    ("This product is absolutely amazing and wonderful!", "positive"),
    ("I love this! Best purchase I've ever made.", "positive"),
    ("Excellent quality, fast delivery, very satisfied.", "positive"),
    ("Outstanding performance, highly recommend to everyone.", "positive"),
    ("Fantastic experience, will definitely buy again.", "positive"),
    ("Great value for money, exceeded all expectations.", "positive"),
    ("Superb craftsmanship and attention to detail.", "positive"),
    ("Impressive results, very happy with this purchase.", "positive"),
    ("Terrific product that works exactly as described.", "positive"),
    ("Wonderful customer service and quick resolution.", "positive"),
    ("This is brilliant, works perfectly every time.", "positive"),
    ("Delighted with the results, five stars!", "positive"),
    ("Could not be happier, absolutely recommend.", "positive"),
    ("Top quality, arrived quickly, great packaging.", "positive"),
    ("Exceptional value, premium feel, highly satisfied.", "positive"),
    # Negative
    ("This is terrible, complete waste of money.", "negative"),
    ("Awful product, broke after one day of use.", "negative"),
    ("Very disappointed, does not work as advertised.", "negative"),
    ("Horrible experience, customer service was useless.", "negative"),
    ("Poor quality, fell apart immediately.", "negative"),
    ("Worst purchase ever made, avoid at all costs.", "negative"),
    ("Defective item, took forever to get a refund.", "negative"),
    ("Completely useless, do not buy this product.", "negative"),
    ("Terrible quality control, arrived damaged.", "negative"),
    ("Dreadful service, waited weeks for delivery.", "negative"),
    ("Broken on arrival, very frustrating experience.", "negative"),
    ("Cheap materials, fell apart within a week.", "negative"),
    ("Misleading description, nothing like the photos.", "negative"),
    ("Total disappointment, would not recommend.", "negative"),
    ("Scam product, does not do what it claims.", "negative"),
    # Neutral
    ("The product arrived on time as expected.", "neutral"),
    ("It works fine, nothing special about it.", "neutral"),
    ("Decent quality for the price point.", "neutral"),
    ("Average product, meets basic requirements.", "neutral"),
    ("Okay, but there are better options available.", "neutral"),
    ("It does what it says, nothing more.", "neutral"),
    ("Standard quality, no complaints but not impressed.", "neutral"),
    ("Acceptable performance for everyday tasks.", "neutral"),
    ("Neither good nor bad, just meets expectations.", "neutral"),
    ("Reasonable product at a fair price point.", "neutral"),
    ("It functions as described, basic but reliable.", "neutral"),
    ("Not amazing but not bad either, it works.", "neutral"),
    ("Average experience, product is mediocre.", "neutral"),
    ("Serviceable quality, does the job adequately.", "neutral"),
    ("Middle of the road, expected better performance.", "neutral"),
]


def _build_pipeline() -> Pipeline:
    """Build sklearn Pipeline: TF-IDF → Calibrated Logistic Regression."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=20_000,
            sublinear_tf=True,
            strip_accents="unicode",
            analyzer="word",
            token_pattern=r"\w{1,}",
            min_df=1,
        )),
        ("clf", CalibratedClassifierCV(
            LogisticRegression(
                C=5.0,
                max_iter=1000,
                solver="lbfgs",
                multi_class="multinomial",
                class_weight="balanced",
                random_state=42,
            ),
            cv=3,
            method="isotonic",
        )),
    ])


def train_and_save() -> None:
    """Train model on synthetic data and persist artifact."""
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    texts, labels = zip(*TRAINING_DATA)

    pipeline = _build_pipeline()
    pipeline.fit(list(texts), list(labels))

    joblib.dump(pipeline, MODEL_FILE, compress=3)
    logger.info("model_trained_and_saved", path=str(MODEL_FILE))


class SentimentModel:
    """Thread-safe sentiment model wrapper with batch inference."""

    def __init__(self, model_path: Path = MODEL_FILE):
        self._path = model_path
        self._pipeline: Pipeline | None = None
        self.version = "sentiment_v1"
        self.loaded_at: float = 0.0

    def load(self) -> None:
        """Load (or train) model artifact."""
        if not self._path.exists():
            logger.info("No artifact found, training model from scratch")
            train_and_save()

        self._pipeline = joblib.load(self._path)
        self.loaded_at = time.time()
        logger.info("model_loaded", path=str(self._path), version=self.version)

    def predict_batch(self, texts: List[str]) -> List[Dict[str, Any]]:
        """
        Run batch inference.

        Returns list of dicts:
          {label, confidence, probabilities: {negative, neutral, positive}}
        """
        if self._pipeline is None:
            raise RuntimeError("Model not loaded. Call load() first.")

        proba_matrix: np.ndarray = self._pipeline.predict_proba(texts)
        classes: List[str] = list(self._pipeline.classes_)

        results = []
        for proba_row in proba_matrix:
            label_idx = int(np.argmax(proba_row))
            results.append({
                "label": classes[label_idx],
                "confidence": float(round(proba_row[label_idx], 4)),
                "probabilities": {
                    cls: float(round(p, 4))
                    for cls, p in zip(classes, proba_row)
                },
            })
        return results

    @staticmethod
    def cache_key(text: str) -> str:
        """Deterministic cache key for a single input text."""
        return f"infer:{hashlib.sha256(text.encode()).hexdigest()}"

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None

    def model_info(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "labels": LABELS,
            "loaded_at": self.loaded_at,
            "path": str(self._path),
        }
