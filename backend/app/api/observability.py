"""Admin observability endpoints: metrics, traces, and audit events."""
from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin
from app.models.audit import AuditEvent
from app.models.user import User
from app.observability.metrics import metrics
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
