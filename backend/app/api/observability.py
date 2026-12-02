"""Admin observability endpoints: metrics, traces, and audit events."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import api_error
from app.core.security import require_admin
from app.models.audit import AuditEvent
from app.models.user import User
from app.observability.metrics import metrics
from app.observability.persistence import (
    persistence_status,
    query_samples,
    query_series,
)
from app.observability.tracing import store

router = APIRouter(tags=["可观测性"])


@router.get("/api/metrics")
def metrics_json(_: Annotated[User, Depends(require_admin)]):
    return {"status": "PASS", "metrics": metrics.snapshot()}


@router.get("/metrics", response_class=PlainTextResponse)
def metrics_prometheus(_: Annotated[User, Depends(require_admin)]):
    return PlainTextResponse(
        metrics.prometheus(),
        media_type="text/plain; version=0.0.4",
    )


@router.get("/api/metrics/prometheus", response_class=PlainTextResponse, include_in_schema=False)
def metrics_prometheus_proxied(_: Annotated[User, Depends(require_admin)]):
    """与 /metrics 相同的内容，挂在 /api 前缀下以便经 nginx 反代抓取。"""
    return PlainTextResponse(
        metrics.prometheus(),
        media_type="text/plain; version=0.0.4",
    )


def _parse_time(value: str, field: str) -> datetime | None:
    if not value:
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise api_error(400, "invalid_time", f"{field} 不是合法的 ISO 时间: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _series_out(row) -> dict:
    return {
        "name": row.name,
        "kind": row.kind,
        "labels": json.loads(row.labels_json or "{}"),
        "provider": row.provider,
        "model": row.model,
        "capability": row.capability,
        "status": row.status,
        "source": row.source,
        "value": row.value,
        "count": row.count,
        "sum": row.total_sum,
        "updated_at": row.updated_at.isoformat() if row.updated_at else "",
    }


def _sample_out(row) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "kind": row.kind,
        "labels": json.loads(row.labels_json or "{}"),
        "provider": row.provider,
        "model": row.model,
        "capability": row.capability,
        "status": row.status,
        "source": row.source,
        "value": row.value,
        "count": row.count,
        "sum": row.total_sum,
        "captured_at": row.captured_at.isoformat() if row.captured_at else "",
    }


@router.get("/api/metrics/persisted")
def persisted_metrics(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    name: str = Query(default=""),
    provider: str = Query(default=""),
    model: str = Query(default=""),
    capability: str = Query(default=""),
    status: str = Query(default=""),
    limit: int = Query(default=500, ge=1, le=2000),
):
    """重启后仍存在的当前累计状态；聚合以每条序列的最新值为准，不叠加历史采样。"""
    rows = query_series(
        db,
        name=name,
        provider=provider,
        model=model,
        capability=capability,
        status=status,
        limit=limit,
    )
    totals: dict[str, float] = {}
    for row in rows:
        value = row.value if row.kind == "counter" else row.count
        totals[row.name] = round(totals.get(row.name, 0.0) + float(value or 0.0), 6)
    return {
        "status": "PASS",
        "total": len(rows),
        "items": [_series_out(row) for row in rows],
        "totals": totals,
    }


@router.get("/api/metrics/history")
def metrics_history(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    name: str = Query(default=""),
    provider: str = Query(default=""),
    model: str = Query(default=""),
    capability: str = Query(default=""),
    status: str = Query(default=""),
    since: str = Query(default=""),
    until: str = Query(default=""),
    limit: int = Query(default=500, ge=1, le=5000),
):
    """按时间范围查询历史采样；采样是时间点快照，不可相加当总量。"""
    since_at = _parse_time(since, "since")
    until_at = _parse_time(until, "until")
    if since_at is None and until_at is None:
        since_at = datetime.now(UTC) - timedelta(hours=24)
    if since_at and until_at and since_at > until_at:
        raise api_error(400, "invalid_range", "since 不能晚于 until")
    rows = query_samples(
        db,
        name=name,
        provider=provider,
        model=model,
        capability=capability,
        status=status,
        since=since_at,
        until=until_at,
        limit=limit,
    )
    return {
        "status": "PASS",
        "total": len(rows),
        "since": since_at.isoformat() if since_at else "",
        "until": until_at.isoformat() if until_at else "",
        "items": [_sample_out(row) for row in rows],
    }


@router.get("/api/metrics/persistence")
def metrics_persistence_status(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    return {"status": "PASS", "persistence": persistence_status(db)}


@router.get("/api/traces")
def recent_traces(
    _: Annotated[User, Depends(require_admin)],
    limit: int = Query(default=20, ge=1, le=100),
):
    return {
        "status": "PASS",
        "items": [trace.as_dict(include_spans=False) for trace in store.recent(limit)],
    }


@router.get("/api/traces/{trace_id}")
def trace_detail(
    trace_id: str,
    _: Annotated[User, Depends(require_admin)],
):
    trace = store.get(trace_id)
    if trace is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trace 不存在或已过期")
    return {"status": "PASS", "trace": trace.as_dict()}


def _audit_out(event: AuditEvent) -> dict:
    try:
        metadata = json.loads(event.metadata_json or "{}")
    except json.JSONDecodeError:
        metadata = {"raw": event.metadata_json}
    return {
        "id": event.id,
        "created_at": event.created_at.isoformat() if event.created_at else "",
        "request_id": event.request_id,
        "trace_id": event.trace_id,
        "actor_id": event.actor_id,
        "action": event.action,
        "resource_type": event.resource_type,
        "resource_id": event.resource_id,
        "result": event.result,
        "client_ip": event.client_ip,
        "user_agent": event.user_agent,
        "metadata": metadata,
    }


@router.get("/api/audit/events")
def list_audit_events(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    action: str = Query(default=""),
    result: str = Query(default=""),
    actor_id: int | None = Query(default=None),
    trace_id: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    filters = []
    if action:
        filters.append(AuditEvent.action == action)
    if result:
        filters.append(AuditEvent.result == result)
    if actor_id is not None:
        filters.append(AuditEvent.actor_id == actor_id)
    if trace_id:
        filters.append(AuditEvent.trace_id == trace_id)
    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*filters)) or 0
    events = db.scalars(
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return {"status": "PASS", "total": total, "items": [_audit_out(event) for event in events]}
