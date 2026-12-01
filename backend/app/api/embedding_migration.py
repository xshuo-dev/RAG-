"""P16 Embedding 向量迁移路由（管理员受控操作）。

安全红线：迁移前强制完整备份；任何步骤失败自动回滚；绝不清除或重建源集合；
真实云端 Embedding 调用无凭据时返回 BLOCKED，不伪造成功。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.management import MigrationRunIn, MigrationStepOut
from app.services import embedding_migration as mig

router = APIRouter(prefix="/api/embedding-migration", tags=["Embedding 迁移"])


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


@router.post("/run", response_model=MigrationStepOut)
def run_migration(
    payload: MigrationRunIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """执行 embedding 向量迁移：备份→建集合→读源→重嵌入→写入→校验→切换→回滚。"""
    plan = mig.run_migration(
        db,
        user,
        target_provider=payload.target_provider,
        target_model=payload.target_model,
        backup_name=payload.backup_name,
    )
    _audit(db, request, user, f"embedding_migration.run.{plan.status.lower()}", "migration", plan.target_collection)
    return MigrationStepOut(**plan.as_dict())


@router.post("/preview")
def preview_migration(
    payload: MigrationRunIn,
    _: Annotated[User, Depends(require_admin)],
):
    """返回迁移计划（不执行），供前端展示源/目标集合与 profile。"""
    plan = mig.plan_migration(payload.target_provider, payload.target_model)
    plan.status = "NOT VERIFIED"
    return MigrationStepOut(**plan.as_dict())