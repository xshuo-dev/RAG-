"""Provider Probe 持久化：脱敏、最新记录语义与过期标记。"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.provider import ProviderProbeRecord
from app.services.provider_gateway import ProviderStatus
from app.services.provider_probe_store import (
    is_stale,
    latest_probe_map,
    probe_history,
    record_probe,
)


def _session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'probes.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return factory


def _status(state: str, *, code: str = "", detail: str = "", response_status: int | None = None) -> ProviderStatus:
    status = ProviderStatus(
        provider_type="llm",
        provider="deepseek",
        configured=True,
        model="deepseek-chat",
        state=state,
        detail=detail,
        latency_ms=12.5,
    )
    status.error_code = code
    status.error_category = "quota" if code == "provider_quota" else ""
    status.response_status = response_status
    return status


def test_latest_failure_does_not_get_overwritten_by_older_success(tmp_path):
    factory = _session(tmp_path)
    with factory() as db:
        first = record_probe(db, _status("AVAILABLE", detail="真实调用成功"))
        second = record_probe(
            db,
            _status(
                "QUOTA_EXHAUSTED",
                code="provider_quota",
                detail="Insufficient Balance sk-secret-value",
                response_status=402,
            ),
        )
        latest = latest_probe_map(db)["llm"]
        assert latest.id == second.id
        assert latest.state == "QUOTA_EXHAUSTED"
        assert latest.response_status == 402
        assert first.id < second.id
        assert "sk-secret-value" not in latest.safe_message
        assert "sk-***" in latest.safe_message
        assert latest.endpoint == "https://api.deepseek.com"


def test_probe_history_filters_and_has_no_secret_columns(tmp_path):
    factory = _session(tmp_path)
    with factory() as db:
        record_probe(db, _status("AVAILABLE"))
        record_probe(db, _status("AUTH_ERROR", code="provider_auth", response_status=401))

        all_records = probe_history(db, limit=10)
        assert len(all_records) == 2
        assert all_records[0].state == "AUTH_ERROR"

        failed = probe_history(db, state="AUTH_ERROR")
        assert len(failed) == 1

        columns = set(ProviderProbeRecord.__table__.columns.keys())
        assert not any("key" in name or "authorization" in name for name in columns)
        assert "safe_message" in columns


def test_stale_probe_is_marked_for_recheck(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "provider_probe_stale_seconds", 60, raising=False)
    factory = _session(tmp_path)
    with factory() as db:
        record = record_probe(db, _status("AVAILABLE"))
        assert is_stale(record) is False
        record.checked_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()
        db.refresh(record)
        assert is_stale(record) is True
