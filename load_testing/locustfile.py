"""
AutoScaleML — Load Testing with Locust
Target: 5,000 concurrent users

Run:
  # Install: pip install locust
  # Headless (5k users, 10-min run):
  locust -f locustfile.py \
      --headless \
      --users 5000 \
      --spawn-rate 100 \
      --run-time 10m \
      --host http://localhost:80 \
      --html report.html \
      --csv results

  # Web UI:
  locust -f locustfile.py --host http://localhost:80
  # Then open http://localhost:8089
"""
import random
from locust import HttpUser, task, between, events
from locust.runners import MasterRunner

# ── Sample texts for inference ────────────────────────────

POSITIVE_TEXTS = [
    "This product is absolutely amazing and exceeded all my expectations.",
    "Incredible service, I would highly recommend to all my friends.",
    "Fantastic quality at a great price, very satisfied with my purchase.",
    "Outstanding experience from start to finish, will definitely return.",
    "Best in class performance, works perfectly for everything I need.",
]

NEGATIVE_TEXTS = [
    "This is a complete waste of money, very disappointed with the quality.",
    "Terrible experience, product broke after one day and support was useless.",
    "Would not recommend this to anyone, complete disappointment.",
    "Awful quality and the delivery was delayed by two weeks.",
    "Nothing like the photos, very misleading product description.",
]

NEUTRAL_TEXTS = [
    "The product arrived on time and works as expected.",
    "Average quality for the price, nothing special but functional.",
    "It works fine, does exactly what it says on the packaging.",
    "Decent product, neither impressed nor disappointed with results.",
    "Okay product, would consider alternatives next time.",
]

ALL_TEXTS = POSITIVE_TEXTS + NEGATIVE_TEXTS + NEUTRAL_TEXTS


def random_batch(min_size: int = 1, max_size: int = 8) -> list:
    """Generate a random batch of texts for inference."""
    size = random.randint(min_size, max_size)
    return random.choices(ALL_TEXTS, k=size)


# ── User behaviors ────────────────────────────────────────

class InferenceUser(HttpUser):
    """
    Simulates a standard API consumer:
    - 80% single/small batch inference
    - 15% health check polls
    - 5% model listing
    Wait time: 0.5–2s between tasks (realistic API usage)
    """
    wait_time = between(0.5, 2.0)
    weight = 70

    @task(8)
    def predict_small_batch(self):
        """Single or small batch inference (most common)."""
        self.client.post(
            "/v1/predict",
            json={
                "texts": random_batch(1, 4),
                "use_cache": True,
            },
            name="/v1/predict [small]",
        )

    @task(2)
    def predict_medium_batch(self):
        """Medium batch inference."""
        self.client.post(
            "/v1/predict",
            json={
                "texts": random_batch(5, 16),
                "use_cache": True,
            },
            name="/v1/predict [medium]",
        )

    @task(1)
    def health_check(self):
        """Liveness probe."""
        with self.client.get("/health", catch_response=True, name="/health") as resp:
            if resp.status_code == 200:
                resp.success()


class BurstUser(HttpUser):
    """
    Simulates burst traffic (CI/CD pipelines, batch jobs):
    - Large batches
    - High frequency
    - No wait between tasks
    """
    wait_time = between(0.05, 0.2)
    weight = 20

    @task
    def predict_large_batch(self):
        self.client.post(
            "/v1/predict",
            json={
                "texts": random_batch(16, 64),
                "use_cache": False,  # Bypass cache for fresh inference
            },
            name="/v1/predict [large-batch]",
        )


class CacheWarmerUser(HttpUser):
    """
    Sends repeated identical texts to warm cache.
    Models realistic repeated-query patterns (e.g., product reviews).
    """
    wait_time = between(0.1, 0.5)
    weight = 10

    WARM_TEXTS = [
        "This product is great!",
        "I hate this service.",
        "Average, nothing special.",
    ]

    @task
    def predict_repeated(self):
        text = random.choice(self.WARM_TEXTS)
        self.client.post(
            "/v1/predict",
            json={"texts": [text], "use_cache": True},
            name="/v1/predict [cached]",
        )


# ── Event hooks for reporting ─────────────────────────────

@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    print(f"\n{'='*60}")
    print(f"  AutoScaleML Load Test Starting")
    print(f"  Target: {environment.host}")
    print(f"{'='*60}\n")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    stats = environment.runner.stats
    total = stats.total
    print(f"\n{'='*60}")
    print(f"  Load Test Complete")
    print(f"  Total Requests : {total.num_requests}")
    print(f"  Total Failures : {total.num_failures}")
    print(f"  Avg Latency    : {total.avg_response_time:.1f}ms")
    print(f"  p95 Latency    : {total.get_response_time_percentile(0.95):.1f}ms")
    print(f"  p99 Latency    : {total.get_response_time_percentile(0.99):.1f}ms")
    print(f"  Max RPS        : {total.max_response_time}")
    print(f"  Failure Rate   : {100 * total.fail_ratio:.2f}%")
    print(f"{'='*60}\n")
