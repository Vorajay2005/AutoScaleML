"""
Prometheus metrics definitions.
All metrics are module-level singletons — safe to import anywhere.
"""
from prometheus_client import Counter, Histogram, Gauge, Summary

# HTTP layer
REQUEST_COUNT = Counter(
    "autoscaleml_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

REQUEST_LATENCY = Histogram(
    "autoscaleml_http_request_duration_seconds",
    "HTTP request duration",
    ["method", "endpoint"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1.0, 2.5, 5.0],
)

ACTIVE_REQUESTS = Gauge(
    "autoscaleml_http_active_requests",
    "Number of in-flight HTTP requests",
)

# Inference
INFERENCE_LATENCY = Histogram(
    "autoscaleml_inference_duration_seconds",
    "ML inference duration (including cache lookup)",
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0],
)

BATCH_SIZE_HISTOGRAM = Histogram(
    "autoscaleml_inference_batch_size",
    "Distribution of inference batch sizes",
    buckets=[1, 2, 4, 8, 16, 32, 64],
)

# Cache
CACHE_HITS = Counter(
    "autoscaleml_cache_hits_total",
    "Total cache hits for inference results",
)

CACHE_MISSES = Counter(
    "autoscaleml_cache_misses_total",
    "Total cache misses for inference results",
)

# Model
MODEL_LOAD_TIME = Gauge(
    "autoscaleml_model_load_duration_seconds",
    "Time taken to load all models at startup",
)
