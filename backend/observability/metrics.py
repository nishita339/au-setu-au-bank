"""Thread-safe MLOps Inference & Observability collector with Prometheus exposition."""

from collections import Counter, deque
import statistics
import threading
import time
from typing import Any, Deque, Dict


class InferenceMetricsCollector:
    """Tracks live throughput, latency percentiles, cache hit tiers, safety blocks, and hallucination catches."""

    def __init__(self, window_size: int = 500) -> None:
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._latencies: Deque[float] = deque(maxlen=window_size)
        self._faithfulness_scores: Deque[float] = deque(maxlen=window_size)
        self.total_requests: int = 0
        self.in_flight: int = 0
        self.peak_in_flight: int = 0
        self.errors: int = 0
        self.pii_redactions: int = 0
        self.verification_fallbacks: int = 0
        self.circuit_breaker_trips: int = 0
        self.total_cost_inr: float = 0.0
        self.routes: Counter = Counter()
        self.cache_tiers: Counter = Counter()
        self.languages: Counter = Counter()

    def begin_request(self) -> None:
        with self._lock:
            self.in_flight += 1
            if self.in_flight > self.peak_in_flight:
                self.peak_in_flight = self.in_flight

    def end_request(
        self,
        *,
        route: str,
        language: str,
        cache_hit: str,
        latency_ms: float,
        pii_redacted: bool,
        faithfulness_score: float,
        cost_inr: float,
        verification_fallback: bool = False,
        error: bool = False,
    ) -> None:
        with self._lock:
            self.in_flight = max(0, self.in_flight - 1)
            self.total_requests += 1
            if error:
                self.errors += 1
            if pii_redacted:
                self.pii_redactions += 1
            if verification_fallback:
                self.verification_fallbacks += 1
            self.total_cost_inr += float(cost_inr or 0.0)
            self.routes[route] += 1
            self.cache_tiers[cache_hit or "none"] += 1
            self.languages[language or "en"] += 1
            self._latencies.append(float(latency_ms))
            if route == "grounded_answer":
                self._faithfulness_scores.append(float(faithfulness_score))

    def record_circuit_trip(self) -> None:
        with self._lock:
            self.circuit_breaker_trips += 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            lats = sorted(self._latencies)
            n = len(lats)
            p50 = round(statistics.median(lats), 2) if n else 0.0
            p95 = round(lats[min(n - 1, int(0.95 * n))], 2) if n else 0.0
            p99 = round(lats[min(n - 1, int(0.99 * n))], 2) if n else 0.0
            mean_faith = (
                round(sum(self._faithfulness_scores) / len(self._faithfulness_scores), 4)
                if self._faithfulness_scores
                else 1.0
            )
            cache_hits = sum(cnt for tier, cnt in self.cache_tiers.items() if tier != "none")
            cache_rate = round(cache_hits / max(1, self.total_requests), 4)
            uptime_sec = round(time.time() - self._started_at, 1)
            return {
                "uptime_seconds": uptime_sec,
                "total_requests": self.total_requests,
                "in_flight": self.in_flight,
                "peak_in_flight": self.peak_in_flight,
                "errors": self.errors,
                "cache_hit_rate": cache_rate,
                "cache_tiers": dict(self.cache_tiers),
                "routes": dict(self.routes),
                "languages": dict(self.languages),
                "latency_ms": {"p50": p50, "p95": p95, "p99": p99},
                "mean_faithfulness": mean_faith,
                "pii_redactions": self.pii_redactions,
                "verification_fallbacks": self.verification_fallbacks,
                "circuit_breaker_trips": self.circuit_breaker_trips,
                "total_estimated_cost_inr": round(self.total_cost_inr, 5),
            }

    def to_prometheus(self) -> str:
        s = self.snapshot()
        lines = [
            "# HELP au_setu_requests_total Total inference queries processed",
            "# TYPE au_setu_requests_total counter",
            f"au_setu_requests_total {s['total_requests']}",
            "# HELP au_setu_in_flight Current concurrent requests in flight",
            "# TYPE au_setu_in_flight gauge",
            f"au_setu_in_flight {s['in_flight']}",
            "# HELP au_setu_cache_hit_rate Rolling exact/LRU/semantic cache hit ratio",
            "# TYPE au_setu_cache_hit_rate gauge",
            f"au_setu_cache_hit_rate {s['cache_hit_rate']}",
            "# HELP au_setu_latency_ms Inference latency percentiles in milliseconds",
            "# TYPE au_setu_latency_ms gauge",
            f'au_setu_latency_ms{{quantile="0.5"}} {s["latency_ms"]["p50"]}',
            f'au_setu_latency_ms{{quantile="0.95"}} {s["latency_ms"]["p95"]}',
            f'au_setu_latency_ms{{quantile="0.99"}} {s["latency_ms"]["p99"]}',
            "# HELP au_setu_faithfulness_score Mean sentence-level citation faithfulness",
            "# TYPE au_setu_faithfulness_score gauge",
            f"au_setu_faithfulness_score {s['mean_faithfulness']}",
            "# HELP au_setu_pii_redactions_total Total queries with PII masked pre-LLM",
            "# TYPE au_setu_pii_redactions_total counter",
            f"au_setu_pii_redactions_total {s['pii_redactions']}",
            "# HELP au_setu_circuit_breaker_trips_total LLM circuit breaker open events",
            "# TYPE au_setu_circuit_breaker_trips_total counter",
            f"au_setu_circuit_breaker_trips_total {s['circuit_breaker_trips']}",
        ]
        for route_name, cnt in s["routes"].items():
            lines.append(f'au_setu_route_total{{route="{route_name}"}} {cnt}')
        return "\n".join(lines) + "\n"


METRICS = InferenceMetricsCollector()
