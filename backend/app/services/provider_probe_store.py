"""Provider Probe 持久化与查询。

一次 Probe 结果只代表检查时的真实状态：
- 最新记录永远按 checked_at/id 倒序取，历史成功不会覆盖之后的失败；
- 超过 ``provider_probe_stale_seconds`` 的记录标记为 stale，前端需提示重新检查；
- 记录中不包含 API Key、Authorization 或原始请求体。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.provider import ProviderProbeRecord
from app.observability.context import request_id_var
from app.observability.metrics import metrics
from app.services.provider_errors import redact_secrets
from app.services.provider_gateway import ProviderStatus, probe_endpoint


def _utcnow() -> datetime:
    return datetime.now(UTC)


def is_stale(record: ProviderProbeRecord, now: datetime | None = None) -> bool:
    checked_at = record.checked_at
    if checked_at is None:
        return True
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)
    reference = now or _utcnow()
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=UTC)
    return reference - checked_at > timedelta(seconds=max(1, settings.provider_probe_stale_seconds))


def record_probe(db: Session, status: ProviderStatus) -> ProviderProbeRecord:
    """保存一次 Probe 结果并记录独立的 Probe 指标（不计入用户生成 Token）。"""
    record = ProviderProbeRecord(
        provider_type=status.provider_type,
        provider=status.provider,
        model=status.model or "",
        endpoint=probe_endpoint(status.provider_type, status.provider),
        state=status.state,
        configured=bool(status.configured),
        degraded=bool(status.degraded),
        error_code=status.error_code or "",
        error_category=status.error_category or "",
        latency_ms=status.latency_ms,
        response_status=status.response_status,
        safe_message=redact_secrets(status.detail or "")[:1000],
        request_id=request_id_var.get() or "",
        checked_at=_utcnow(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    metrics.increment(
        "provider_probe_total",
        {"provider_type": status.provider_type, "state": status.state or "UNKNOWN"},
    )
    return record


def latest_probe_records(
    db: Session,
    *,
    provider_type: str | None = None,
    limit: int = 200,
) -> list[ProviderProbeRecord]:
    """按时间倒序返回记录；调用方按 provider_type 取首条即为最新。"""
    query = select(ProviderProbeRecord)
    if provider_type:
        query = query.where(ProviderProbeRecord.provider_type == provider_type)
    query = query.order_by(ProviderProbeRecord.checked_at.desc(), ProviderProbeRecord.id.desc()).limit(limit)
    return list(db.scalars(query).all())


def latest_probe_map(db: Session, provider_type: str | None = None) -> dict[str, ProviderProbeRecord]:
    latest: dict[str, ProviderProbeRecord] = {}
    for record in latest_probe_records(db, provider_type=provider_type):
        latest.setdefault(record.provider_type, record)
    return latest


def probe_history(
    db: Session,
    *,
    provider_type: str | None = None,
    provider: str | None = None,
    state: str | None = None,
    limit: int = 50,
) -> list[ProviderProbeRecord]:
    query = select(ProviderProbeRecord)
    if provider_type:
        query = query.where(ProviderProbeRecord.provider_type == provider_type)
    if provider:
        query = query.where(ProviderProbeRecord.provider == provider)
    if state:
        query = query.where(ProviderProbeRecord.state == state)
    query = query.order_by(ProviderProbeRecord.checked_at.desc(), ProviderProbeRecord.id.desc()).limit(limit)
    return list(db.scalars(query).all())
