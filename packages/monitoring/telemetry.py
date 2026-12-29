"""Lightweight tracing and metrics helper with optional OpenTelemetry integration."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from typing import Any, Generator

try:
    from opentelemetry import trace as otel_trace

    _OTEL_TRACER = otel_trace.get_tracer("overturn")
except Exception:
    _OTEL_TRACER = None


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = defaultdict(int)
        self._timings: dict[str, list[float]] = defaultdict(list)

    def inc(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._counters[name] += value

    def observe(self, name: str, ms: float) -> None:
        with self._lock:
            bucket = self._timings[name]
            bucket.append(ms)
            if len(bucket) > 500:
                del bucket[:-500]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            timings_summary = {}
            for k, vals in self._timings.items():
                if vals:
                    s = sorted(vals)
                    timings_summary[k] = {
                        "count": len(s),
                        "avg_ms": round(sum(s) / len(s), 2),
                        "p95_ms": round(s[min(len(s) - 1, int(0.95 * len(s)))], 2),
                    }
            return {"counters": dict(self._counters), "timings": timings_summary}


metrics = MetricsRegistry()


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Generator[None, None, None]:
    t0 = time.perf_counter()
    if _OTEL_TRACER is not None:
        with _OTEL_TRACER.start_as_current_span(name, attributes=attributes or {}):
            try:
                yield
            finally:
                metrics.observe(name, (time.perf_counter() - t0) * 1000)
    else:
        try:
            yield
        finally:
            metrics.observe(name, (time.perf_counter() - t0) * 1000)
