"""Request correlation, structured access logs, metrics, and root trace spans."""
from __future__ import annotations

import time

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.observability.context import (
    new_span_id,
    normalize_request_id,
    normalize_trace_id,
    request_id_var,
    reset_context,
    span_id_var,
    trace_id_var,
)
from app.observability.logs import get_logger
from app.observability.metrics import metrics
from app.observability.tracing import Span, Trace, store

logger = get_logger("rag.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        reset_context()
        request_id = normalize_request_id(request.headers.get("x-request-id"))
        trace_id = normalize_trace_id(request.headers.get("x-trace-id"))
        request_id_var.set(request_id)
        trace_id_var.set(trace_id)
        root = Span(
            span_id=new_span_id(),
            parent_span_id="",
            name="http.request",
            started_at=time.time(),
            attributes={
                "method": request.method,
                "path": request.url.path,
                "client_ip": request.client.host if request.client else "",
            },
        )
        span_id_var.set(root.span_id)
        trace = Trace(
            trace_id=trace_id,
            request_id=request_id,
            started_at=root.started_at,
            spans=[root],
        )
        store.put(trace)
        started = time.perf_counter()
        response = None
        try:
            response = await call_next(request)
            root.status = "OK"
            return response
        except Exception as exc:  # noqa: BLE001 convert unhandled errors to correlation-aware 500
            root.status = "ERROR"
            root.error = f"{type(exc).__name__}: {exc}"[:500]
            logger.exception("unhandled request error")
            response = JSONResponse(
                status_code=500,
                content={"detail": "服务器内部错误", "request_id": request_id, "trace_id": trace_id},
            )
            return response
        finally:
            duration = time.perf_counter() - started
            status_code = getattr(response, "status_code", 500)
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            root.ended_at = time.time()
            root.attributes["status_code"] = status_code
            root.attributes["route"] = route_path
            trace.ended_at = root.ended_at
            metrics.increment(
                "http_requests_total",
                {"method": request.method, "route": route_path, "status": status_code},
            )
            metrics.observe(
                "http_request_duration_seconds",
                duration,
                {"method": request.method, "route": route_path},
            )
            logger.info(
                "request completed",
                extra={
                    "event": "http.request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round(duration * 1000, 3),
                    "client_ip": request.client.host if request.client else "",
                    "attributes": {"route": route_path},
                },
            )
            if response is not None:
                response.headers["X-Request-ID"] = request_id
                response.headers["X-Trace-ID"] = trace_id

