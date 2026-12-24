"""Metrics: a summary of recent requests, for the whole shop and for each route."""

import math
import threading
import time
from collections import defaultdict, deque
from typing import NamedTuple


class Sample(NamedTuple):
    at: float
    route: str
    status: int
    duration_ms: float


class Metrics:
    """Remembers recent requests and summarises them."""

    def __init__(self, window_seconds: float = 60, max_samples: int = 20_000) -> None:
        self.window_seconds = window_seconds
        self._samples: deque[Sample] = deque(maxlen=max_samples)
        self._lock = threading.Lock()

    def record(self, route: str, status: int, duration_ms: float) -> None:
        with self._lock:
            self._samples.append(Sample(time.monotonic(), route, status, duration_ms))

    def snapshot(self) -> dict:
        oldest = time.monotonic() - self.window_seconds
        with self._lock:
            samples = [s for s in self._samples if s.at >= oldest]
        by_route: defaultdict[str, list[Sample]] = defaultdict(list)
        for sample in samples:
            by_route[sample.route].append(sample)
        return {
            "window_seconds": self.window_seconds,
            **summarise(samples),
            "routes": {route: summarise(group) for route, group in sorted(by_route.items())},
        }


def summarise(samples: list[Sample]) -> dict:
    # 4xx means the visitor asked for something wrong. Only 5xx is the shop's fault.
    errors = sum(s.status >= 500 for s in samples)
    durations = sorted(s.duration_ms for s in samples)
    return {
        "requests": len(samples),
        "errors": errors,
        "error_rate": errors / len(samples) if samples else 0,
        "latency_ms": {"p50": percentile(durations, 50), "p95": percentile(durations, 95)},
    }


def percentile(ordered: list[float], percent: int) -> float:
    """The value that `percent` percent of the list is at or below."""
    if not ordered:
        return 0
    return round(ordered[math.ceil(len(ordered) * percent / 100) - 1], 1)
