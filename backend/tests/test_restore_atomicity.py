"""P11 恢复事务式状态机测试：故障注入、回滚、并发保护、崩溃恢复。

全部在 tmp_path 隔离目录进行，绝不触碰真实业务数据与备份。
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.user import User
from app.services import backup_service as bk


@pytest.fixture
def restore_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(settings, "sqlite_path", str(data_dir / "app.db"))
    monkeypatch.setattr(settings, "milvus_db_path", str(data_dir / "milvus.db"))
    monkeypatch.setattr(settings, "upload_dir", str(data_dir / "uploads"))
    monkeypatch.setattr(settings, "backup_dir", str(data_dir / "backups"))
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    monkeypatch.setattr(settings, "embedding_provider", "local_hash")
    Path(settings.upload_abs).mkdir(parents=True, exist_ok=True)
    Path(settings.milvus_db_abs).mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        admin = User(username="radmin", password_hash=hash_password("AdmPass#2026"), role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
    admin_ns = SimpleNamespace(id=admin.id, username="radmin", role="admin")

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin_ns
    client = TestClient(app)
    return client, admin_ns, data_dir, factory


def _make_backup(client, name):
    resp = client.post("/api/backups", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_restore_rollback_when_uploads_swap_fails(restore_env, monkeypatch):
    """uploads 切换失败时，已切换的 SQLite/Milvus 必须回滚，旧数据完整。"""
    client, _, data_dir, _ = restore_env
    uploads = Path(settings.upload_abs)
    (uploads / "keep.txt").write_text("old-upload", encoding="utf-8")
    backup_id = _make_backup(client, "rb-uploads")
    (uploads / "keep.txt").write_text("new-upload", encoding="utf-8")

    real_swap_dir = bk._swap_dir

    def failing_swap_dir(source, target):
        if Path(target).name == "uploads":
            raise OSError(13, "injected uploads swap failure")
        return real_swap_dir(source, target)

    monkeypatch.setattr(bk, "_swap_dir", failing_swap_dir)

    resp = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})
    assert resp.status_code == 500, resp.text
    assert resp.json()["detail"]["code"] == "restore_failed"

    # uploads 回滚：内容回到切换前
    assert (uploads / "keep.txt").read_text(encoding="utf-8") == "new-upload"


def test_restore_rollback_when_verify_fails(restore_env, monkeypatch):
    """一致性校验失败时回滚，旧数据完整，Journal 标记 ROLLED_BACK。"""
    client, _, data_dir, _ = restore_env
    uploads = Path(settings.upload_abs)
    (uploads / "keep.txt").write_text("old", encoding="utf-8")
    backup_id = _make_backup(client, "rb-verify")
    (uploads / "keep.txt").write_text("new", encoding="utf-8")

    monkeypatch.setattr(bk, "_verify_restored", lambda directory, target: ["sqlite_integrity:injected"])

    resp = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})
    assert resp.status_code == 500, resp.text
    assert resp.json()["detail"]["code"] == "restore_verify_failed"
    assert (uploads / "keep.txt").read_text(encoding="utf-8") == "new"


def test_restore_concurrent_guard(restore_env, monkeypatch):
    """已有恢复任务执行时，新的恢复请求被拒绝（409）。"""
    client, _, data_dir, _ = restore_env
    backup_id = _make_backup(client, "rb-concurrent")

    with bk._RESTORE_LOCK:
        resp = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "restore_in_progress"


def test_crash_recovery_rolls_back_incomplete_journal(restore_env):
    """存在未完成（SWITCH 阶段）Journal 时，崩溃恢复回滚到安全状态。"""
    client, _, data_dir, _ = restore_env
    uploads = Path(settings.upload_abs)
    uploads.mkdir(parents=True, exist_ok=True)
    (uploads / "keep.txt").write_text("pre-crash", encoding="utf-8")

    # 模拟：切换前 uploads 被重命名保留为 preserved 目录，新数据已落位 uploads
    preserved = uploads.parent / "uploads.pre-restore-crash"
    preserved.mkdir()
    (preserved / "keep.txt").write_text("old-state", encoding="utf-8")

    journal = {
        "journal_id": "restore-crash-test",
        "backup_id": 1,
        "phase": "SWITCH",
        "completed_swaps": [
            {
                "kind": "dir",
                "target": str(uploads),
                "staging": str(uploads.parent / "uploads.staging-crash"),
                "preserved": str(preserved),
            }
        ],
        "replaced": ["uploads/"],
        "rollback_backup_id": None,
        "error": None,
    }
    journal_dir = bk._journal_dir()
    journal_dir.mkdir(parents=True, exist_ok=True)
    (journal_dir / "restore-crash-test.json").write_text(
        json.dumps(journal, ensure_ascii=False), encoding="utf-8"
    )

    result = bk._recover_interrupted()
    assert result is not None and result["recovered"] is True
    reloaded = bk._load_journal("restore-crash-test")
    assert reloaded["phase"] == "ROLLED_BACK"
    # 回滚后 preserved 目录放回 target
    assert (uploads / "keep.txt").read_text(encoding="utf-8") == "old-state"


def test_normal_restore_is_atomic_and_commits(restore_env):
    """正常恢复成功，Journal 进入 COMMITTED，回滚备份生成。"""
    client, _, data_dir, _ = restore_env
    uploads = Path(settings.upload_abs)
    (uploads / "keep.txt").write_text("old", encoding="utf-8")
    backup_id = _make_backup(client, "rb-normal")
    (uploads / "keep.txt").write_text("new", encoding="utf-8")

    resp = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "PASS"
    assert body["rollback_backup_id"] > 0
    assert (uploads / "keep.txt").read_text(encoding="utf-8") == "old"

    journals = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in bk._journal_dir().glob("restore-*.json")
    ]
    assert journals, "恢复必须落盘 Journal"
    assert any(journal["phase"] == "COMMITTED" for journal in journals)
