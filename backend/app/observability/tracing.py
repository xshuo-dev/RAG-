"""In-memory distributed-trace style span recorder for local observability."""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field

from app.core.config import settings
from app.observability.context import new_span_id, span_id_var


@dataclass
class Span:
    span_id: str
    parent_span_id: str
    name: str
    started_at: float
    ended_at: float = 0.0
    status: str = "OK"
    attributes: dict = field(default_factory=dict)
    error: str = ""

    def as_dict(self) -> dict:
        return {
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": round((self.ended_at - self.started_at) * 1000, 3)
            if self.ended_at
            else None,
            "status": self.status,
            "attributes": self.attributes,
            "error": self.error,
        }


@dataclass
class Trace:
    trace_id: str
    request_id: str
    started_at: float
    spans: list[Span] = field(default_factory=list)
    ended_at: float = 0.0
    attributes: dict = field(default_factory=dict)

    def as_dict(self, include_spans: bool = True) -> dict:
        payload = {
            "trace_id": self.trace_id,
            "request_id": self.request_id,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": round((self.ended_at - self.started_at) * 1000, 3)
            if self.ended_at
            else None,
            "attributes": self.attributes,
            "span_count": len(self.spans),
        }
        if include_spans:
            payload["spans"] = [span.as_dict() for span in self.spans]
        return payload


class TraceStore:
    def __init__(self, max_traces: int = 500) -> None:
        self._lock = threading.Lock()
        self._traces: OrderedDict[str, Trace] = OrderedDict()
        self._max = max(10, max_traces)

    def put(self, trace: Trace) -> None:
        with self._lock:
            self._traces[trace.trace_id] = trace
            self._traces.move_to_end(trace.trace_id)
            while len(self._traces) > self._max:
                self._traces.popitem(last=False)

    def get(self, trace_id: str) -> Trace | None:
        with self._lock:
            return self._traces.get(trace_id)

    def recent(self, limit: int = 20) -> list[Trace]:
        with self._lock:
            items = list(self._traces.values())
        return list(reversed(items))[: max(1, min(limit, 100))]


store = TraceStore(getattr(settings, "trace_store_size", 500))


@contextmanager
def span(name: str, **attributes):
    from app.observability.context import trace_id_var

    trace = store.get(trace_id_var.get())
    if trace is None:
        yield None
        return
    parent = span_id_var.get()
    child = Span(
        span_id=new_span_id(),
        parent_span_id=parent,
        name=name,
        started_at=time.time(),
        attributes=attributes,
    )
    previous_span = span_id_var.get()
    span_id_var.set(child.span_id)
    try:
        yield child
    except Exception as exc:
        child.status = "ERROR"
        child.error = f"{type(exc).__name__}: {exc}"[:500]
        raise
    finally:
        child.ended_at = time.time()
        trace.spans.append(child)
        span_id_var.set(previous_span)

