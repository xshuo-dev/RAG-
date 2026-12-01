"""Provider 探测记录：保存最近一次真实连接测试的可审计结果。

安全边界：只保存脱敏后的端点、状态与错误码，绝不保存 API Key、
Authorization 头或未经脱敏的异常堆栈。
"""
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ProviderProbeRecord(Base):
    __tablename__ = "provider_probe_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    endpoint: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    degraded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    error_category: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    safe_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False, index=True)
