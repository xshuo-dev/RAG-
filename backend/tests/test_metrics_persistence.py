"""RCF-01: 指标持久化、重启恢复与口径隔离测试。"""
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.security import get_current_user
from app.main import app
from app.observability.metrics import MetricsRegistry
from app.observability.persistence import (
    flush_metrics,
    query_samples,
    query_series,
    reset_persistence_state,
    restore_metrics,
)


def _session_factory(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'metrics.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def _counter_value(snapshot, name, labels=None):
    total = 0.0
    for item in snapshot["counters"]:
        if item["name"] != name:
            continue
        if labels and not all(item["labels"].get(k) == v for k, v in labels.items()):
            continue
        total += item["value"]
    return total


def test_metrics_restore_after_restart(tmp_path):
    factory = _session_factory(tmp_path)
    reset_persistence_state()
    registry = MetricsRegistry()
    registry.increment("http_requests_total", {"method": "GET", "route": "/api/health", "status": 200}, 3)
    registry.observe("retrieval_duration_seconds", 0.2, {"provider": "local_hash"})

    with factory() as db:
        flush_metrics(db, registry=registry, force=True)

    restored = MetricsRegistry()
    with factory() as db:
        count = restore_metrics(db, registry=restored)

    assert count == 2
    snapshot = restored.snapshot()
    assert _counter_value(snapshot, "http_requests_total") == 3
    histogram = next(item for item in snapshot["histograms"] if item["name"] == "retrieval_duration_seconds")
    assert histogram["count"] == 1
    assert histogram["sum"] == 0.2


def test_unknown_usage_stays_unknown_after_restore(tmp_path):
    factory = _session_factory(tmp_path)
    reset_persistence_state()
    registry = MetricsRegistry()
    registry.increment("llm_generation_requests_total", {"source": "unit", "result": "success"})
    registry.increment("llm_usage_total", {"source": "unit", "model": "m", "status": "MISSING"})

    with factory() as db:
        flush_metrics(db, registry=registry, force=True)

    restored = MetricsRegistry()
    with factory() as db:
        restore_metrics(db, registry=restored)
    snapshot = restored.snapshot()

    assert _counter_value(snapshot, "llm_usage_total", {"status": "MISSING"}) == 1
    assert _counter_value(snapshot, "llm_tokens_total") == 0
    assert _counter_value(snapshot, "llm_prompt_tokens_total") == 0


def test_probe_not_counted_as_generation(tmp_path):
    factory = _session_factory(tmp_path)
    reset_persistence_state()
    registry = MetricsRegistry()
    registry.increment("provider_probe_total", {"provider_type": "llm", "state": "QUOTA_EXHAUSTED"})

    with factory() as db:
        flush_metrics(db, registry=registry, force=True)
    restored = MetricsRegistry()
    with factory() as db:
        restore_metrics(db, registry=restored)
    snapshot = restored.snapshot()

    assert _counter_value(snapshot, "provider_probe_total") == 1
    assert _counter_value(snapshot, "llm_generation_requests_total") == 0
    assert _counter_value(snapshot, "llm_tokens_total") == 0


def test_cost_counter_is_not_double_counted_by_repeated_flush(tmp_path):
    factory = _session_factory(tmp_path)
    reset_persistence_state()
    registry = MetricsRegistry()
    labels = {
        "model": "m",
        "status": "KNOWN",
        "source": "chat",
        "price_source": "unit",
        "price_effective_at": "2026-12-01",
    }
    registry.increment("llm_cost_total", labels, 0.25)

    with factory() as db:
        flush_metrics(db, registry=registry, force=True)
        flush_metrics(db, registry=registry, force=True)

    restored = MetricsRegistry()
    with factory() as db:
        restore_metrics(db, registry=restored)
        rows = query_series(db, name="llm_cost_total")

    assert len(rows) == 1
    assert _counter_value(restored.snapshot(), "llm_cost_total") == 0.25


def test_series_dimensions_and_history_query(tmp_path):
    factory = _session_factory(tmp_path)
    reset_persistence_state()
    registry = MetricsRegistry()
    registry.increment(
        "llm_generation_requests_total",
        {"source": "chat", "model": "deepseek-chat", "provider": "deepseek", "result": "failure"},
    )

    with factory() as db:
        flush_metrics(db, registry=registry, force=True)
        rows = query_series(db, provider="deepseek", model="deepseek-chat", status="failure")
        samples = query_samples(db, name="llm_generation_requests_total")

    assert len(rows) == 1
    assert rows[0].capability == ""
    assert rows[0].source == "chat"
    assert len(samples) == 1
    assert json.loads(samples[0].labels_json)["provider"] == "deepseek"


def test_persisted_metrics_api_requires_admin_and_returns_status(tmp_path):
    from app.core.database import get_db

    factory = _session_factory(tmp_path)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    client = TestClient(app)
    assert client.get("/api/metrics/persisted").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, username="admin", role="admin"
    )
    app.dependency_overrides[get_db] = _override_db
    try:
        persisted = client.get("/api/metrics/persisted")
        assert persisted.status_code == 200
        assert persisted.json()["status"] == "PASS"
        history = client.get("/api/metrics/history")
        assert history.status_code == 200
        assert history.json()["status"] == "PASS"
        state = client.get("/api/metrics/persistence")
        assert state.status_code == 200
        assert "series_count" in state.json()["persistence"]
        invalid = client.get("/api/metrics/history?since=not-a-time")
        assert invalid.status_code == 400
    finally:
        app.dependency_overrides.clear()
