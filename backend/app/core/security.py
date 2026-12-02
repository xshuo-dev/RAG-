"""安全模块：密码哈希（bcrypt）+ JWT 签发校验 + FastAPI 鉴权依赖。"""
import base64
import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.observability.context import bind_user

JWT_ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = settings.jwt_expire_minutes

_bearer = HTTPBearer(auto_error=False)


# bcrypt 只处理前 72 字节，超过会直接抛 ValueError。
# 先把口令做 SHA-256 再 Base64，得到定长 44 字节输入，既能支持任意长度口令，
# 又不会像"直接截断"那样让不同口令共享同一前缀。
_BCRYPT_PREFIX = "sha256$"


def _normalize_password(plain: str) -> str:
    """把任意长度口令折成 bcrypt 能安全接受的定长字符串。"""
    raw = (plain or "").encode("utf-8")
    if len(raw) <= 72:
        return plain
    digest = base64.b64encode(hashlib.sha256(raw).digest()).decode("ascii")
    return f"{_BCRYPT_PREFIX}{digest}"


def hash_password(plain: str) -> str:
    """用 bcrypt 对明文密码加盐哈希，返回存储用的密文字符串。"""
    normalized = _normalize_password(plain).encode("utf-8")
    return bcrypt.hashpw(normalized, bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """校验明文密码是否与 bcrypt 密文匹配；密文非法时返回 False 而非抛异常。"""
    try:
        normalized = _normalize_password(plain).encode("utf-8")
        return bcrypt.checkpw(normalized, hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user: User) -> str:
    """为用户签发带过期时间（12 小时）的 JWT，payload 含 id/用户名/角色。"""
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "pv": _password_stamp(getattr(user, "password_hash", "")),
        "exp": datetime.now(UTC) + timedelta(minutes=TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def _password_stamp(password_hash: str) -> str:
    """口令哈希的不可逆指纹：改密后旧 token 自动失效。"""
    return hashlib.sha256((password_hash or "").encode("utf-8")).hexdigest()[:16]


def _decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期，请重新登录") from None
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "无效的登录凭证") from None


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """FastAPI 鉴权依赖：解析 Bearer Token 并查出对应的用户对象。"""
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    payload = _decode_token(credentials.credentials)
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户不存在")
    # 改造前签发的旧 token 没有 pv，无法判断口令是否已轮换，直接拒绝。
    token_stamp = payload.get("pv")
    if not token_stamp or token_stamp != _password_stamp(user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录凭证已失效，请重新登录")
    bind_user(user.id)
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """鉴权依赖：要求当前用户为管理员，否则返回 403。"""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "仅管理员可访问该功能")
    return user
