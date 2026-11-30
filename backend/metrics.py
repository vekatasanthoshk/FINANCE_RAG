"""Thread-safe in-process counters for the ops dashboard."""
import threading
from collections import Counter


class Metrics:
    def __init__(self):
        self._lock = threading.Lock()
        self._counts: Counter = Counter()
        self._tools: Counter = Counter()
        self._latency_ms = 0.0

    def inc(self, key: str, n: int = 1) -> None:
        with self._lock:
            self._counts[key] += n

    def tool_used(self, name: str) -> None:
        with self._lock:
            self._tools[name] += 1

    def add_latency(self, ms: float) -> None:
        with self._lock:
            self._latency_ms += ms

    def snapshot(self) -> dict:
        with self._lock:
            total = self._counts["total_queries"]
            return {
                "total_queries": total,
                "blocked_queries": self._counts["blocked_queries"],
                "blocked_outputs": self._counts["blocked_outputs"],
                "pii_redactions": self._counts["pii_redactions"],
                "llm_failures": self._counts["llm_failures"],
                "avg_latency_ms": round(self._latency_ms / total) if total else 0,
                "tool_usage": dict(self._tools),
            }


metrics = Metrics()
