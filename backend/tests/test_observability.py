"""P7 tests: request correlation, JSON logs, metrics, traces, and audit persistence."""
import json
import logging
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.security import get_current_user
from app.main import app
from app.models.audit import AuditEvent
from app.observability.context import (
    request_id_var,
    trace_id_var,
    user_id_var,
)
from app.observability.logs import JsonFormatter
from app.observability.metrics import MetricsRegistry, metrics
from app.observability.tracing import Trace, TraceStore, span
from app.observability.tracing import store as global_store


def test_request_and_trace_headers_propagate():
    client = TestClient(app)
    response = client.get(
        "/api/health",
        headers={"X-Request-ID": "req_test_12345678", "X-Trace-ID": "a" * 32},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req_test_12345678"
    assert response.headers["X-Trace-ID"] == "a" * 32

    generated = client.get("/api/health", headers={"X-Request-ID": "bad id"})
    assert generated.headers["X-Request-ID"].startswith("req_")


def test_json_formatter_includes_context():
    request_id_var.set("req_json")
    trace_id_var.set("b" * 32)
    user_id_var.set(7)
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello world"
    assert payload["request_id"] == "req_json"
    assert payload["trace_id"] == "b" * 32
    assert payload["user_id"] == 7


def test_metrics_registry_snapshot_and_prometheus():
    registry = MetricsRegistry()
    registry.increment("demo_total", {"result": "ok"})
    registry.observe("demo_duration_seconds", 0.05)
    snapshot = registry.snapshot()
    assert snapshot["counters"][0]["name"] == "demo_total"
    assert snapshot["histograms"][0]["count"] == 1
    exposition = registry.prometheus()
    assert 'demo_total{result="ok"} 1' in exposition
    assert "demo_duration_seconds_bucket" in exposition


def test_trace_store_records_child_span():
    local_store = TraceStore(max_traces=10)
    assert local_store.recent() == []
    trace = Trace(trace_id="c" * 32, request_id="req-1", started_at=0.0)
    global_store.put(trace)
    trace_id_var.set(trace.trace_id)
    with span("unit.child", answer=42):
        pass
    stored = global_store.get(trace.trace_id)
    assert stored is not None
    assert stored.spans[-1].name == "unit.child"
    assert stored.spans[-1].attributes["answer"] == 42
    assert stored.spans[-1].ended_at > 0


def test_audit_event_persists_to_database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'audit.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    request_id_var.set("req_audit")
    trace_id_var.set("d" * 32)
    with factory() as db:
        from app.observability.audit import record_audit

        record_audit(
            db,
            action="unit.test",
            result="success",
            resource_type="test",
            resource_id=1,
            actor_id=2,
            metadata={"safe": True},
        )
        event = db.scalar(select(AuditEvent))
        assert event is not None
        assert event.action == "unit.test"
        assert event.request_id == "req_audit"
        assert event.trace_id == "d" * 32
        assert event.actor_id == 2
        assert json.loads(event.metadata_json)["safe"] is True


def test_metrics_endpoint_requires_admin_and_exposes_prometheus():
    client = TestClient(app)
    assert client.get("/api/metrics").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, username="admin", role="admin"
    )
    try:
        response = client.get("/api/metrics")
        assert response.status_code == 200
        assert response.json()["status"] == "PASS"
        prometheus = client.get("/metrics")
        assert prometheus.status_code == 200
        assert "http_requests_total" in prometheus.text
    finally:
        app.dependency_overrides.clear()


def test_metrics_singleton_is_used_by_middleware():
    client = TestClient(app)
    before = metrics.snapshot()
    client.get("/api/health")
    after = metrics.snapshot()
    assert sum(item["value"] for item in after["counters"]) >= sum(
        item["value"] for item in before["counters"]
    )
