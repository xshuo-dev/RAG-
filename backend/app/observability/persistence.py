"""Observability 指标持久化。

设计：
1. ``metric_series`` 保存每个 (name, labels) 的最新累计状态，用于重启恢复；
2. ``metric_samples`` 按 ``METRICS_HISTORY_INTERVAL_SECONDS`` 低频采样，用于时间范围查询；
3. 只写入发生变化的序列，避免每个请求都同步写库；
4. 历史采样保留 ``METRICS_RETENTION_DAYS`` 天，过期数据在后台清理。

重要语义：多条历史采样不能相加当作总量。总量以 ``metric_series`` /
重启恢复后的最新值为准，历史接口只做时间点查询。
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.metrics import MetricSample, MetricSeries
from app.observability.logs import get_logger
from app.observability.metrics import HISTOGRAM_BUCKETS, MetricsRegistry, metrics

logger = get_logger("rag.metrics")

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_last_values: dict[tuple[str, str], tuple] = {}
_last_flush_at: datetime | None = None
_last_history_at: datetime | None = None
_last_retention_at: datetime | None = None
_flush_count = 0
_error_count = 0
_last_error = ""


def _utcnow() -> datetime:
    # 使用 epoch + 显式 UTC，避免宿主本地时区影响（部分运行环境会改写 now()）。
    return datetime.fromtimestamp(time.time(), UTC)


def _as_utc(value: datetime) -> datetime:
    """统一为 UTC，避免宿主/容器本地时区写入造成时间范围偏差。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _labels_hash(labels: dict) -> str:
    canonical = json.dumps(labels, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _series_dimensions(labels: dict) -> dict[str, str]:
    return {
        "provider": str(labels.get("provider") or labels.get("provider_type") or ""),
        "model": str(labels.get("model") or ""),
        "capability": str(labels.get("capability") or labels.get("provider_type") or ""),
        "status": str(labels.get("status") or labels.get("result") or labels.get("state") or ""),
        "source": str(labels.get("source") or ""),
    }


def _signature(item: dict) -> tuple:
    if "count" in item:
        return (
            "histogram",
            int(item.get("count") or 0),
            round(float(item.get("sum") or 0.0), 6),
            json.dumps(item.get("buckets") or {}, sort_keys=True),
            int(item.get("count_inf") or 0),
        )
    return ("counter", round(float(item.get("value") or 0.0), 6))


def _upsert_series(session: Session, item: dict, *, captured_at: datetime) -> None:
    labels = item.get("labels") or {}
    labels_json = json.dumps(labels, sort_keys=True, ensure_ascii=False)
    labels_hash = _labels_hash(labels)
    row = session.scalar(
        select(MetricSeries).where(
            MetricSeries.name == item["name"],
            MetricSeries.labels_hash == labels_hash,
        )
    )
    is_histogram = "count" in item
    dims = _series_dimensions(labels)
    if row is None:
        row = MetricSeries(
            name=item["name"],
            kind="histogram" if is_histogram else "counter",
            labels_json=labels_json,
            labels_hash=labels_hash,
            **dims,
        )
        session.add(row)
    row.updated_at = captured_at
    if is_histogram:
        row.count = int(item.get("count") or 0)
        row.total_sum = float(item.get("sum") or 0.0)
        row.buckets_json = json.dumps(item.get("buckets") or {}, sort_keys=True)
        row.value = None
    else:
        row.value = float(item.get("value") or 0.0)
        row.count = None
        row.total_sum = None
        row.buckets_json = ""


def _add_sample(session: Session, item: dict, *, captured_at: datetime) -> None:
    labels = item.get("labels") or {}
    is_histogram = "count" in item
    session.add(
        MetricSample(
            name=item["name"],
            kind="histogram" if is_histogram else "counter",
            labels_json=json.dumps(labels, sort_keys=True, ensure_ascii=False),
            labels_hash=_labels_hash(labels),
            **_series_dimensions(labels),
            value=None if is_histogram else float(item.get("value") or 0.0),
            count=int(item.get("count") or 0) if is_histogram else None,
            total_sum=float(item.get("sum") or 0.0) if is_histogram else None,
            buckets_json=json.dumps(item.get("buckets") or {}, sort_keys=True) if is_histogram else "",
            captured_at=captured_at,
        )
    )


def flush_metrics(
    session: Session | None = None,
    *,
    registry: MetricsRegistry | None = None,
    force: bool = False,
    now: datetime | None = None,
) -> int:
    """把当前指标状态写入数据库，返回新增或更新的序列数量。"""
    global _last_flush_at, _last_history_at, _last_retention_at, _flush_count, _error_count, _last_error
    registry = registry or metrics
    snapshot = registry.snapshot()
    captured_at = _as_utc(now or _utcnow())
    own_session = session is None
    db = session or SessionLocal()
    try:
        history_due = (
            _last_history_at is None
            or (captured_at - _last_history_at).total_seconds()
            >= max(1, settings.metrics_history_interval_seconds)
        )
        written = 0
        for item in snapshot["counters"] + snapshot["histograms"]:
            key = (item["name"], _labels_hash(item.get("labels") or {}))
            signature = _signature(item)
            changed = _last_values.get(key) != signature
            if changed or force:
                _upsert_series(db, item, captured_at=captured_at)
                _last_values[key] = signature
                written += 1
            if history_due:
                _add_sample(db, item, captured_at=captured_at)

        retention_due = (
            _last_retention_at is None
            or (captured_at - _last_retention_at).total_seconds() >= 3600
        )
        if retention_due:
            cutoff = captured_at - timedelta(days=max(1, settings.metrics_retention_days))
            db.execute(delete(MetricSample).where(MetricSample.captured_at < cutoff))
            _last_retention_at = captured_at

        db.commit()
        _last_flush_at = captured_at
        if history_due:
            _last_history_at = captured_at
        _flush_count += 1
        return written
    except Exception as exc:  # noqa: BLE001 后台持久化失败不能影响业务请求
        db.rollback()
        _error_count += 1
        _last_error = f"{type(exc).__name__}: {exc}"[:300]
        logger.exception("metrics persistence flush failed")
        raise
    finally:
        if own_session:
            db.close()


def restore_metrics(
    session: Session | None = None,
    *,
    registry: MetricsRegistry | None = None,
) -> int:
    """启动时把已持久化的序列恢复到内存注册表，返回恢复的序列数量。"""
    registry = registry or metrics
    own_session = session is None
    db = session or SessionLocal()
    try:
        rows = list(db.scalars(select(MetricSeries)).all())
        for row in rows:
            try:
                labels = json.loads(row.labels_json or "{}")
            except json.JSONDecodeError:
                labels = {}
            if row.kind == "histogram":
                try:
                    buckets = json.loads(row.buckets_json or "{}")
                    ordered = [int(buckets.get(str(boundary), 0)) for boundary in HISTOGRAM_BUCKETS]
                    ordered.append(int(row.count or 0))
                except (json.JSONDecodeError, ValueError, TypeError):
                    ordered = None
                registry.restore_histogram(
                    row.name,
                    labels,
                    count=int(row.count or 0),
                    total=float(row.total_sum or 0.0),
                    buckets=ordered,
                )
            else:
                registry.restore_counter(row.name, labels, float(row.value or 0.0))
        return len(rows)
    finally:
        if own_session:
            db.close()


def _loop() -> None:
    while not _stop.wait(max(1, settings.metrics_persist_interval_seconds)):
        try:
            flush_metrics()
        except Exception:  # noqa: BLE001 已记录，后台线程继续
            continue


def start_metrics_persistence() -> bool:
    global _thread
    if not settings.metrics_persist_enabled:
        return False
    with _lock:
        if _thread is not None and _thread.is_alive():
            return True
        _stop.clear()
        _thread = threading.Thread(target=_loop, name="metrics-persistence", daemon=True)
        _thread.start()
        return True


def stop_metrics_persistence(*, flush: bool = True) -> None:
    global _thread
    _stop.set()
    thread = _thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=10)
    _thread = None
    if flush:
        try:
            flush_metrics()
        except Exception:  # noqa: BLE001 关闭阶段失败只记录
            pass


def reset_persistence_state() -> None:
    """测试辅助：清空进程内去重状态，不删除数据库数据。"""
    global _last_flush_at, _last_history_at, _last_retention_at, _flush_count, _error_count, _last_error
    _last_values.clear()
    _last_flush_at = None
    _last_history_at = None
    _last_retention_at = None
    _flush_count = 0
    _error_count = 0
    _last_error = ""


def query_series(
    session: Session,
    *,
    name: str = "",
    provider: str = "",
    model: str = "",
    capability: str = "",
    status: str = "",
    limit: int = 500,
) -> list[MetricSeries]:
    query = select(MetricSeries)
    if name:
        query = query.where(MetricSeries.name == name)
    if provider:
        query = query.where(MetricSeries.provider == provider)
    if model:
        query = query.where(MetricSeries.model == model)
    if capability:
        query = query.where(MetricSeries.capability == capability)
    if status:
        query = query.where(MetricSeries.status == status)
    query = query.order_by(MetricSeries.name, MetricSeries.id).limit(max(1, min(limit, 2000)))
    return list(session.scalars(query).all())


def query_samples(
    session: Session,
    *,
    name: str = "",
    provider: str = "",
    model: str = "",
    capability: str = "",
    status: str = "",
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 500,
) -> list[MetricSample]:
    query = select(MetricSample)
    if name:
        query = query.where(MetricSample.name == name)
    if provider:
        query = query.where(MetricSample.provider == provider)
    if model:
        query = query.where(MetricSample.model == model)
    if capability:
        query = query.where(MetricSample.capability == capability)
    if status:
        query = query.where(MetricSample.status == status)
    if since is not None:
        query = query.where(MetricSample.captured_at >= since)
    if until is not None:
        query = query.where(MetricSample.captured_at <= until)
    query = query.order_by(MetricSample.captured_at.desc(), MetricSample.id.desc()).limit(max(1, min(limit, 5000)))
    return list(session.scalars(query).all())


def persistence_status(session: Session) -> dict:
    series_count = session.scalar(select(func.count()).select_from(MetricSeries)) or 0
    sample_count = session.scalar(select(func.count()).select_from(MetricSample)) or 0
    latest_sample = session.scalar(select(func.max(MetricSample.captured_at)))
    latest_series = session.scalar(select(func.max(MetricSeries.updated_at)))
    # 以数据库中的最近落盘时间为准，避免进程内时间变量与持久化状态不一致。
    last_persisted = latest_series or _last_flush_at
    return {
        "enabled": bool(settings.metrics_persist_enabled),
        "worker_alive": bool(_thread is not None and _thread.is_alive()),
        "interval_seconds": settings.metrics_persist_interval_seconds,
        "history_interval_seconds": settings.metrics_history_interval_seconds,
        "retention_days": settings.metrics_retention_days,
        "series_count": int(series_count),
        "sample_count": int(sample_count),
        "flush_count": _flush_count,
        "flush_errors": _error_count,
        "last_error": _last_error,
        "last_flush_at": _as_utc(last_persisted).isoformat() if last_persisted else "",
        "last_sample_at": latest_sample.isoformat() if latest_sample else "",
    }
