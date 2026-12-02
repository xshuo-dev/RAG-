"""认证与用户管理路由。"""
import ipaddress
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.knowledge_scope import ensure_default_scope
from app.core.rate_limit import (
    login_ip_limiter,
    login_limiter,
    register_limiter,
    username_check_limiter,
)
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from app.models.user import User
from app.observability.audit import record_audit
from app.observability.context import bind_user
from app.observability.metrics import metrics
from app.schemas.user import (
    ChangePasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["认证"])


def _is_trusted_proxy(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return host in {"localhost", "testclient"}


def _client(request: Request) -> tuple[str, str]:
    """解析客户端 IP：仅当直接对端是内网/本机反向代理时才信任转发头。"""
    peer = request.client.host if request.client else ""
    forwarded = request.headers.get("x-real-ip", "").strip()
    if not forwarded:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = forwarded if forwarded and _is_trusted_proxy(peer) else peer
    return (ip, request.headers.get("user-agent", ""))


def _rate_limited() -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "请求过于频繁，请稍后再试",
        headers={"Retry-After": "60"},
    )


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """注册新用户；用户名重复返回 409，密码用 bcrypt 加密后入库。"""
    client_ip, _ = _client(request)
    if not register_limiter.allow(client_ip or "unknown"):
        raise _rate_limited()
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "用户名已被注册")
    user = User(username=body.username, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    ensure_default_scope(db)
    _, user_agent = _client(request)
    record_audit(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    metrics.increment("auth_registrations_total", {"result": "success"})
    return MessageResponse(message="注册成功，请登录")


@router.get("/check-username")
def check_username(username: str, request: Request, db: Annotated[Session, Depends(get_db)]):
    """检查用户名是否已被占用，供注册页实时查重。"""
    client_ip, _ = _client(request)
    if not username_check_limiter.allow(client_ip or "unknown"):
        raise _rate_limited()
    exists = db.scalar(select(User).where(User.username == username)) is not None
    return {"username": username, "exists": exists}


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """校验用户名密码，通过则签发 JWT 并返回用户角色。"""
    client_ip, _ = _client(request)
    account_key = f"{client_ip or 'unknown'}|{body.username.strip().lower()}"
    if not login_ip_limiter.allow(client_ip or "unknown") or not login_limiter.allow(account_key):
        raise _rate_limited()
    user = db.scalar(select(User).where(User.username == body.username))
    _, user_agent = _client(request)
    if user is None or not verify_password(body.password, user.password_hash):
        metrics.increment("auth_logins_total", {"result": "failure"})
        record_audit(
            db,
            action="auth.login",
            result="failure",
            resource_type="user",
            metadata={"username": body.username},
            client_ip=client_ip,
            user_agent=user_agent,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    bind_user(user.id)
    metrics.increment("auth_logins_total", {"result": "success"})
    record_audit(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return TokenResponse(
        access_token=create_access_token(user),
        username=user.username,
        role=user.role,
    )


@router.get("/me", response_model=UserOut)
def me(user: Annotated[User, Depends(get_current_user)]):
    """返回当前登录用户的资料。"""
    return UserOut.from_user(user)


@router.put("/password", response_model=MessageResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """修改当前用户密码：先校验原密码，再用 bcrypt 重新哈希新密码。"""
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "原密码错误")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    client_ip, user_agent = _client(request)
    record_audit(
        db,
        action="auth.password_change",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return MessageResponse(message="密码修改成功，请重新登录")


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    """用户列表（仅管理员）。"""
    return [UserOut.from_user(u) for u in db.scalars(select(User).order_by(User.id)).all()]
