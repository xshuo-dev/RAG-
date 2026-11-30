"""R5 备份管理路由：创建、列表、详情、校验、下载、恢复预检查与恢复。

安全红线：备份绝不包含 .env / API Key / JWT Secret；恢复必须校验、二次确认并记录审计。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.management import (
    BackupCreateIn,
    BackupListResponse,
    BackupOut,
    BackupVerifyOut,
    MessageOut,
    RestoreIn,
    RestoreOut,
    RestorePrecheckOut,
)
from app.services import backup_service as bk

router = APIRouter(prefix="/api/backups", tags=["备份管理"])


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


def _out(record) -> BackupOut:
    return BackupOut(**bk.backup_out(record))


@router.post("", response_model=BackupOut, status_code=201)
def create_backup(
    payload: BackupCreateIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """创建完整备份（SQLite + Milvus + 上传文件 + 配置模板，排除所有敏感凭据）。"""
    record = bk.create_backup(db, user, payload.name)
    _audit(db, request, user, "backup.create", "backup", record.id)
    return _out(record)


@router.get("", response_model=BackupListResponse)
def list_backups(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    total, rows = bk.list_backups(db, page, page_size)
    return BackupListResponse(total=total, items=[_out(row) for row in rows])


@router.get("/{backup_id}", response_model=BackupOut)
def backup_detail(
    backup_id: int,
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    return _out(bk.get_backup(db, backup_id))


@router.post("/{backup_id}/verify", response_model=BackupVerifyOut)
def verify_backup(
    backup_id: int,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """校验备份完整性（文件存在性 + SHA256）。失败返回 409 且不伪装成功。"""
    result = bk.verify_backup(db, user, backup_id)
    _audit(db, request, user, "backup.verify", "backup", backup_id)
    return BackupVerifyOut(**result)


@router.get("/{backup_id}/download")
def download_backup(
    backup_id: int,
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    """下载备份为 zip（含 manifest，不含任何密钥）。"""
    zip_path = bk.download_path(db, backup_id)
    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=f"rag-studio-backup-{zip_path.stem}.zip",
    )


@router.post("/{backup_id}/restore-precheck", response_model=RestorePrecheckOut)
def restore_precheck(
    backup_id: int,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """恢复预检查：校验备份 + 确认当前数据可回滚。存在失败项时标记 restore_blocked。"""
    result = bk.restore_precheck(db, user, backup_id)
    _audit(db, request, user, "backup.restore_precheck", "backup", backup_id)
    return RestorePrecheckOut(**result)


@router.post("/{backup_id}/restore", response_model=RestoreOut)
def restore_backup(
    backup_id: int,
    payload: RestoreIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """恢复备份：先校验、再生成回滚备份、最后确认覆盖（非静默）。"""
    result = bk.restore_backup(db, user, backup_id, payload.confirm)
    _audit(db, request, user, "backup.restore", "backup", backup_id)
    return RestoreOut(**result)


@router.delete("/{backup_id}", response_model=MessageOut)
def delete_backup(
    backup_id: int,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """删除备份记录及其目录。仅管理员，且明确记录审计。"""
    import shutil
    from pathlib import Path

    record = bk.get_backup(db, backup_id)
    directory = Path(record.directory)
    if directory.exists():
        shutil.rmtree(directory)
    db.delete(record)
    db.commit()
    _audit(db, request, user, "backup.delete", "backup", backup_id)
    return MessageOut(message="备份已删除")
