"""
AutoScaleML — Async Stress Test (no Locust dependency)
Uses asyncio + aiohttp to fire 5,000 concurrent requests.

Usage:
  python stress_test.py --url http://localhost:80 --concurrency 5000 --total 50000

Results:
  - Throughput (req/s)
  - p50/p95/p99 latency
  - Error rate
  - Success breakdown
"""
import asyncio
import argparse
import json
import random
import statistics
import time
from dataclasses import dataclass, field
from typing import List

import aiohttp

SAMPLE_TEXTS = [
    "This product is absolutely amazing and I love it!",
    "Terrible experience, would not recommend to anyone.",
    "Average product, does what it says nothing more.",
    "Outstanding quality and fast shipping, very happy.",
    "Complete waste of money, broke after two days.",
    "Decent value for price, works as expected.",
    "Best purchase I've ever made, exceeded all expectations.",
    "Disappointed with quality, misleading advertising.",
]


@dataclass
class Results:
    latencies: List[float] = field(default_factory=list)
    status_codes: List[int] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float = 0.0

    @property
    def total(self) -> int:
        return len(self.latencies) + len(self.errors)

    @property
    def success_count(self) -> int:
        return sum(1 for s in self.status_codes if 200 <= s < 300)

    @property
    def error_count(self) -> int:
        return len(self.errors) + sum(1 for s in self.status_codes if s >= 400)

    @property
    def throughput(self) -> float:
        duration = self.end_time - self.start_time
        return self.total / duration if duration > 0 else 0.0

    def percentile(self, p: float) -> float:
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * p / 100)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    def print_report(self):
        print(f"\n{'='*60}")
        print(f"  AutoScaleML Stress Test Report")
        print(f"{'='*60}")
        print(f"  Total Requests : {self.total:,}")
        print(f"  Successful     : {self.success_count:,}")
        print(f"  Failed         : {self.error_count:,}")
        print(f"  Error Rate     : {100 * self.error_count / max(self.total, 1):.2f}%")
        print(f"  Duration       : {self.end_time - self.start_time:.1f}s")
        print(f"  Throughput     : {self.throughput:.1f} req/s")
        if self.latencies:
            print(f"  Latency p50    : {self.percentile(50):.1f}ms")
            print(f"  Latency p95    : {self.percentile(95):.1f}ms")
            print(f"  Latency p99    : {self.percentile(99):.1f}ms")
            print(f"  Latency max    : {max(self.latencies):.1f}ms")
            print(f"  Latency mean   : {statistics.mean(self.latencies):.1f}ms")
        if self.errors[:3]:
            print(f"\n  Sample errors:")
            for e in self.errors[:3]:
                print(f"    - {e}")
        print(f"{'='*60}\n")


async def send_request(
    session: aiohttp.ClientSession,
    url: str,
    results: Results,
    semaphore: asyncio.Semaphore,
) -> None:
    payload = {
        "texts": random.choices(SAMPLE_TEXTS, k=random.randint(1, 4)),
        "use_cache": True,
    }
    async with semaphore:
        start = time.perf_counter()
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                latency_ms = (time.perf_counter() - start) * 1000
                results.latencies.append(latency_ms)
                results.status_codes.append(resp.status)
                if resp.status >= 400:
                    body = await resp.text()
                    results.errors.append(f"HTTP {resp.status}: {body[:100]}")
        except asyncio.TimeoutError:
            results.errors.append("Timeout after 10s")
        except aiohttp.ClientError as e:
            results.errors.append(f"Connection error: {e}")
        except Exception as e:
            results.errors.append(f"Unexpected error: {e}")


async def run_stress_test(
    base_url: str,
    total_requests: int,
    concurrency: int,
    ramp_up_seconds: int = 10,
) -> Results:
    results = Results()
    predict_url = f"{base_url}/v1/predict"

    print(f"\n{'='*60}")
    print(f"  AutoScaleML Stress Test")
    print(f"  URL          : {predict_url}")
    print(f"  Total Reqs   : {total_requests:,}")
    print(f"  Concurrency  : {concurrency:,}")
    print(f"  Ramp-up      : {ramp_up_seconds}s")
    print(f"{'='*60}\n")

    semaphore = asyncio.Semaphore(concurrency)

    connector = aiohttp.TCPConnector(
        limit=concurrency,
        limit_per_host=concurrency,
        ttl_dns_cache=300,
        enable_cleanup_closed=True,
    )

    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
        results.start_time = time.perf_counter()

        # Ramp up: batch requests to avoid thundering herd
        batch_size = max(1, concurrency // ramp_up_seconds)
        tasks = []
        dispatched = 0

        while dispatched < total_requests:
            current_batch = min(batch_size, total_requests - dispatched)
            batch_tasks = [
                asyncio.create_task(send_request(session, predict_url, results, semaphore))
                for _ in range(current_batch)
            ]
            tasks.extend(batch_tasks)
            dispatched += current_batch

            if dispatched % (total_requests // 10) < batch_size:
                pct = 100 * dispatched // total_requests
                print(f"  Progress: {pct}% ({dispatched:,}/{total_requests:,}) "
                      f"— {results.success_count} OK, {results.error_count} errors")

            await asyncio.sleep(1 / ramp_up_seconds)

        await asyncio.gather(*tasks, return_exceptions=True)
        results.end_time = time.perf_counter()

    return results


def main():
    parser = argparse.ArgumentParser(description="AutoScaleML Stress Test")
    parser.add_argument("--url", default="http://localhost:80", help="Base URL")
    parser.add_argument("--total", type=int, default=10_000, help="Total requests")
    parser.add_argument("--concurrency", type=int, default=500, help="Concurrent requests")
    parser.add_argument("--ramp-up", type=int, default=10, help="Ramp-up seconds")
    args = parser.parse_args()

    results = asyncio.run(
        run_stress_test(
            base_url=args.url,
            total_requests=args.total,
            concurrency=args.concurrency,
            ramp_up_seconds=args.ramp_up,
        )
    )
    results.print_report()

    # Exit non-zero if error rate > 1%
    if results.error_count / max(results.total, 1) > 0.01:
        exit(1)


if __name__ == "__main__":
    main()
