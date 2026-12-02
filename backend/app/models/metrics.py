"""Observability 指标持久化：当前序列状态 + 低频历史采样。

计数器是单调累计值，重启后必须从上次持久化的值继续累加；
历史采样只用于时间范围查询，不能把多条采样相加当作总量。
"""
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class MetricSeries(Base):
    """每个 (metric name, labels) 的最新持久化状态。"""

    __tablename__ = "metric_series"
    __table_args__ = (UniqueConstraint("name", "labels_hash", name="uq_metric_series_name_labels"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    labels_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    labels_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    capability: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_sum: Mapped[float | None] = mapped_column(Float, nullable=True)
    buckets_json: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False, index=True)


class MetricSample(Base):
    """按固定间隔写入的历史采样，保留期由 METRICS_RETENTION_DAYS 控制。"""

    __tablename__ = "metric_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    labels_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    labels_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    capability: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_sum: Mapped[float | None] = mapped_column(Float, nullable=True)
    buckets_json: Mapped[str] = mapped_column(Text, default="", nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False, index=True)
