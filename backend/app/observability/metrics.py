"""Small in-process metrics registry with JSON and Prometheus exposition."""
from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, field

HISTOGRAM_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _labels_key(labels: dict | None) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((str(key), str(value)) for key, value in (labels or {}).items()))


def _format_labels(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    body = ",".join(f'{key}="{value}"' for key, value in labels)
    return "{" + body + "}"


@dataclass
class _Histogram:
    buckets: list[int] = field(default_factory=lambda: [0] * (len(HISTOGRAM_BUCKETS) + 1))
    count: int = 0
    total: float = 0.0


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple], float] = defaultdict(float)
        self._histograms: dict[tuple[str, tuple], _Histogram] = defaultdict(_Histogram)

    def increment(self, name: str, labels: dict | None = None, value: float = 1.0) -> None:
        with self._lock:
            self._counters[(name, _labels_key(labels))] += value

    def observe(self, name: str, value: float, labels: dict | None = None) -> None:
        with self._lock:
            histogram = self._histograms[(name, _labels_key(labels))]
            histogram.count += 1
            histogram.total += value
            # Prometheus 的 le 桶是累积计数：观测值会同时落进它之前的所有桶，
            # 否则 histogram_quantile()/P95 会严重偏低。
            matched_at: int | None = None
            for index, boundary in enumerate(HISTOGRAM_BUCKETS):
                if value <= boundary:
                    matched_at = index
                    break
            start = matched_at if matched_at is not None else len(HISTOGRAM_BUCKETS)
            for index in range(start, len(HISTOGRAM_BUCKETS) + 1):
                histogram.buckets[index] += 1

    def snapshot(self) -> dict:
        with self._lock:
            counters = [
                {"name": name, "labels": dict(labels), "value": round(value, 6)}
                for (name, labels), value in sorted(self._counters.items())
            ]
            histograms = []
            for (name, labels), histogram in sorted(self._histograms.items()):
                histograms.append(
                    {
                        "name": name,
                        "labels": dict(labels),
                        "count": histogram.count,
                        "sum": round(histogram.total, 6),
                        "buckets": {
                            str(boundary): histogram.buckets[index]
                            for index, boundary in enumerate(HISTOGRAM_BUCKETS)
                        },
                        "count_inf": histogram.buckets[-1],
                    }
                )
            return {"counters": counters, "histograms": histograms}

    def prometheus(self) -> str:
        lines: list[str] = []
        with self._lock:
            for (name, labels), value in sorted(self._counters.items()):
                lines.append(f"{name}{_format_labels(labels)} {value:g}")
            for (name, labels), histogram in sorted(self._histograms.items()):
                bucket_name = name if name.endswith("_bucket") else name + "_bucket"
                for index, boundary in enumerate(HISTOGRAM_BUCKETS):
                    bucket_labels = dict(labels)
                    bucket_labels["le"] = str(boundary)
                    lines.append(
                        f"{bucket_name}{_format_labels(_labels_key(bucket_labels))} "
                        f"{histogram.buckets[index]:g}"
                    )
                inf_labels = dict(labels)
                inf_labels["le"] = "+Inf"
                lines.append(
                    f"{bucket_name}{_format_labels(_labels_key(inf_labels))} "
                    f"{histogram.buckets[-1]:g}"
                )
                lines.append(
                    f"{name}_count{_format_labels(labels)} {histogram.count:g}"
                )
                lines.append(
                    f"{name}_sum{_format_labels(labels)} {histogram.total:g}"
                )
        return "\n".join(lines) + ("\n" if lines else "")

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._histograms.clear()

    def restore_counter(self, name: str, labels: dict | None, value: float) -> None:
        """启动恢复：只提升到已持久化的值，避免重复恢复时回退累计量。"""
        with self._lock:
            key = (name, _labels_key(labels))
            self._counters[key] = max(self._counters.get(key, 0.0), float(value))

    def restore_histogram(
        self,
        name: str,
        labels: dict | None,
        *,
        count: int,
        total: float,
        buckets: list[int] | None = None,
    ) -> None:
        """启动恢复：仅在内存中不存在该序列时写入，避免覆盖当前进程的新样本。"""
        with self._lock:
            key = (name, _labels_key(labels))
            if key in self._histograms:
                return
            restored = _Histogram(
                buckets=list(buckets) if buckets else [0] * (len(HISTOGRAM_BUCKETS) + 1),
                count=int(count),
                total=float(total),
            )
            if len(restored.buckets) != len(HISTOGRAM_BUCKETS) + 1:
                restored.buckets = [0] * (len(HISTOGRAM_BUCKETS) + 1)
            self._histograms[key] = restored


metrics = MetricsRegistry()

