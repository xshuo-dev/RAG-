"""R5 配置管理路由：系统配置、用户偏好、检索/分块/模型参数、安全状态。

安全红线：服务端敏感环境变量不可通过接口修改，任何响应都不含密钥明文。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import api_error
from app.core.security import get_current_user, require_admin
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.management import (
    ResetConfirmIn,
    SecurityInfoOut,
    ServerInfoOut,
    SettingItem,
    SettingsResponse,
    SettingUpdateIn,
    UserSettingsResponse,
    UserSettingsUpdateIn,
)
from app.services import settings_service as st

router = APIRouter(prefix="/api/settings", tags=["配置管理"])

# 允许通过接口读取的配置分组
READABLE_GROUPS = ("retrieval", "chunk", "model", "graph")


def _audit(db, request: Request, user: User, action: str, resource_type: str, resource_id) -> None:
    record_audit(
        db,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )


def _to_item(raw: dict) -> SettingItem:
    return SettingItem(**raw)


@router.get("", response_model=SettingsResponse)
def read_settings(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """读取全部系统配置分组（当前生效值 + 默认值 + 来源）。"""
    groups = {
        group: [_to_item(row) for row in st.list_group(db, group)] for group in READABLE_GROUPS
    }
    return SettingsResponse(groups=groups)


@router.get("/retrieval", response_model=list[SettingItem])
def read_retrieval(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return [_to_item(row) for row in st.list_group(db, "retrieval")]


@router.get("/chunk", response_model=list[SettingItem])
def read_chunk(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return [_to_item(row) for row in st.list_group(db, "chunk")]


@router.get("/model", response_model=list[SettingItem])
def read_model(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return [_to_item(row) for row in st.list_group(db, "model")]


@router.get("/graph", response_model=list[SettingItem])
def read_graph(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return [_to_item(row) for row in st.list_group(db, "graph")]


@router.get("/server", response_model=ServerInfoOut)
def read_server_info(_: Annotated[User, Depends(require_admin)]):
    """系统基本配置（只读，仅管理员）。"""
    return ServerInfoOut(**st.server_info())


@router.get("/security", response_model=SecurityInfoOut)
def read_security_info(_: Annotated[User, Depends(require_admin)]):
    """安全参数状态：仅管理员可见，仅状态与非敏感值，不含密钥明文。"""
    return SecurityInfoOut(**st.security_info())


@router.get("/user", response_model=UserSettingsResponse)
def read_user_settings(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """当前用户偏好（按用户隔离）。"""
    return UserSettingsResponse(items=[_to_item(row) for row in st.read_user_preferences(db, user)])


@router.put("/user", response_model=UserSettingsResponse)
def update_user_settings(
    payload: UserSettingsUpdateIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    items = st.update_user_preferences(db, user, payload.changes)
    _audit(db, request, user, "settings.user.update", "user_settings", user.id)
    return UserSettingsResponse(items=[_to_item(row) for row in items])


@router.post("/user/reset", response_model=UserSettingsResponse)
def reset_user_settings(
    payload: ResetConfirmIn,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    items = st.reset_user_preferences(db, user, payload.confirm)
    _audit(db, request, user, "settings.user.reset", "user_settings", user.id)
    return UserSettingsResponse(items=[_to_item(row) for row in items])


@router.put("/{group}", response_model=list[SettingItem])
def update_settings(
    group: str,
    payload: SettingUpdateIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """更新指定分组的运行时配置（仅管理员），仅允许白名单内的参数。"""
    if group not in READABLE_GROUPS:
        raise api_error(404, "setting_group_not_found", f"配置分组 {group} 不存在")
    items = st.update_group(db, user, group, payload.changes)
    _audit(db, request, user, f"settings.group.update.{group}", "settings", group)
    return [_to_item(row) for row in items]


@router.post("/{group}/reset", response_model=dict)
def reset_settings(
    group: str,
    payload: ResetConfirmIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """恢复默认值（仅管理员，需要二次确认 confirm=true）。"""
    if group not in READABLE_GROUPS:
        raise api_error(404, "setting_group_not_found", f"配置分组 {group} 不存在")
    result = st.reset_group(db, user, group, payload.confirm)
    _audit(db, request, user, f"settings.group.reset.{group}", "settings", group)
    result["items"] = [_to_item(row).model_dump() for row in result["items"]]
    return result

