"""管理员安全引导：空库生成一次性随机口令，已有账号绝不静默重置。"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import INSECURE_ADMIN_PASSWORDS, settings
from app.models.user import User


def _write_one_time_password(password: str) -> str:
    path = Path(settings.bootstrap_admin_abs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "RAG Studio initial administrator credentials\n"
        f"username={settings.admin_username}\n"
        f"password={password}\n"
        "Change this password after login, then delete this file.\n",
        encoding="utf-8",
    )
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return str(path)


def ensure_admin(db: Session) -> User | None:
    """确保至少存在一个管理员，返回创建/找到的管理员。

    - 空库且显式配置强口令：创建该管理员。
    - 空库且未配置口令：生成随机口令，写入 gitignored 的一次性文件。
    - 已有管理员：不改密、不删除任何用户。
    """
    existing = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
    if existing is not None:
        return existing

    configured = settings.admin_initial_password.strip()
    if configured in INSECURE_ADMIN_PASSWORDS:
        raise ValueError("ADMIN_INITIAL_PASSWORD 不可使用弱口令")
    if configured and len(configured) < 10:
        raise ValueError("ADMIN_INITIAL_PASSWORD 至少需要 10 位")

    password = configured or secrets.token_urlsafe(24)
    from app.core.security import hash_password

    user = User(
        username=settings.admin_username,
        password_hash=hash_password(password),
        role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if not configured and settings.auto_bootstrap_admin:
        path = _write_one_time_password(password)
        print(f"[RAG Studio] 已生成一次性管理员口令，请从 {path} 读取并登录后立即修改。")
    return user


def rotate_admin_password(db: Session, username: str, new_password: str) -> User:
    """显式轮换管理员口令；调用方负责授权和确认。"""
    if new_password in INSECURE_ADMIN_PASSWORDS or len(new_password) < 10:
        raise ValueError("新管理员口令必须是至少 10 位的非弱口令")
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        raise LookupError(f"管理员不存在：{username}")
    if user.role != "admin":
        raise PermissionError(f"用户不是管理员：{username}")
    from app.core.security import hash_password

    user.password_hash = hash_password(new_password)
    db.commit()
    return user


def admin_count(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(User).where(User.role == "admin")) or 0)
