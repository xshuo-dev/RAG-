"""管理员引导与轮换安全测试（临时 SQLite，真实 ORM 组件）。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.bootstrap import ensure_admin, rotate_admin_password
from app.core.config import settings
from app.core.database import Base
from app.core.security import verify_password
from app.models.user import User


def _session(tmp_path, monkeypatch) -> Session:
    monkeypatch.setattr(settings, "admin_initial_password", "", raising=False)
    monkeypatch.setattr(settings, "auto_bootstrap_admin", False, raising=False)
    engine = create_engine(f"sqlite:///{tmp_path / 'admin.db'}")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_empty_database_never_creates_weak_default(tmp_path, monkeypatch):
    db = _session(tmp_path, monkeypatch)
    user = ensure_admin(db)
    assert user is not None
    assert not verify_password("123456", user.password_hash)
    assert db.query(User).count() == 1
    db.close()


def test_existing_admin_is_not_reset(tmp_path, monkeypatch):
    db = _session(tmp_path, monkeypatch)
    first = ensure_admin(db)
    original_hash = first.password_hash
    second = ensure_admin(db)
    assert second.id == first.id
    assert second.password_hash == original_hash
    db.close()


def test_rotate_admin_password(tmp_path, monkeypatch):
    db = _session(tmp_path, monkeypatch)
    user = ensure_admin(db)
    rotate_admin_password(db, user.username, "NewStrongPassword#2026")
    db.refresh(user)
    assert verify_password("NewStrongPassword#2026", user.password_hash)
    db.close()
