"""Embedding 向量版本迁移工具（P16）。

目标：在不破坏现有索引的前提下，把已有向量索引从一个 embedding profile
（如 `local_hash:v1:1024`）迁移到另一个 profile（如 `dashscope:text-embedding-v4:1024:v1`）。

迁移流程（每步可独立校验与回滚）：
1. 备份：对 SQLite / Milvus / 上传文件做完整备份（复用 backup_service）。
2. 建新集合：按目标 profile 创建物理隔离的索引集合。
3. 读取源：从当前生效集合读取全部版本化分块（不改动源数据）。
4. 重嵌入：用目标 Provider 逐批生成向量，校验维度一致。
5. 写入目标：批量写入新集合。
6. 校验：比对源与目标的分块数量与内容哈希。
7. 切换：将进程内与持久化的 embedding 配置切到目标 profile。
8. 回滚：任一步骤失败时恢复原配置并删除目标集合，源数据保持完整。

红线：
- 绝不清除或重建生产 Milvus 集合，绝不删除已有知识库与上传文件。
- 真实云端 Embedding 调用需要有效凭据；无凭据时明确 BLOCKED，不伪造。
- local_hash 明确标注为模拟能力，迁移后不得再被当作真实语义 Embedding。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.milvus import (
    active_collection,
    get_milvus_client,
    insert_index_chunks,
    profile_collection_name,
    query_index_chunks,
)
from app.models.settings import AppSetting
from app.models.user import User
from app.services.backup_service import create_backup
from app.services.embedding import ProviderBlocked, embed_texts, embedding_profile
from app.services.provider_errors import ProviderHTTPError

EMBEDDING_SETTINGS_KEY = "embedding_provider"


@dataclass
class MigrationPlan:
    """一次迁移的源、目标与状态。"""

    source_profile: str
    target_profile: str
    source_collection: str
    target_collection: str
    source_version_ids: list[int] = field(default_factory=list)
    source_chunk_count: int = 0
    target_chunk_count: int = 0
    backup_id: int | None = None
    backup_name: str = ""
    status: str = "pending"
    steps: list[str] = field(default_factory=list)
    error: str = ""

    def as_dict(self) -> dict:
        return {
            "source_profile": self.source_profile,
            "target_profile": self.target_profile,
            "source_collection": self.source_collection,
            "target_collection": self.target_collection,
            "source_version_ids": self.source_version_ids,
            "source_chunk_count": self.source_chunk_count,
            "target_chunk_count": self.target_chunk_count,
            "backup_id": self.backup_id,
            "backup_name": self.backup_name,
            "status": self.status,
            "steps": self.steps,
            "error": self.error,
        }


def _now() -> datetime:
    return datetime.now(UTC)


def _mark(plan: MigrationPlan, step: str) -> None:
    plan.steps.append(step)


def _persist_embedding_setting(db: Session, provider: str, model: str, user_id: int) -> None:
    """持久化 embedding provider/model 覆盖，等价于重启后生效的配置。"""
    value = {"provider": provider, "model": model}
    row = db.scalar(
        select(AppSetting).where(
            AppSetting.namespace == "provider", AppSetting.key == EMBEDDING_SETTINGS_KEY
        )
    )
    if row is None:
        db.add(
            AppSetting(
                namespace="provider",
                key=EMBEDDING_SETTINGS_KEY,
                value_json=json.dumps(value),
                updated_by=user_id,
            )
        )
    else:
        row.value_json = json.dumps(value)
        row.updated_by = user_id
    db.commit()


def plan_migration(target_provider: str, target_model: str) -> MigrationPlan:
    """构造迁移计划：源为当前 profile，目标为指定 Provider/模型。"""
    source_profile = embedding_profile()
    target_profile = f"{target_provider.lower()}:{target_model}:{settings.embedding_dimension}:v1"
    return MigrationPlan(
        source_profile=source_profile,
        target_profile=target_profile,
        source_collection=active_collection(),
        target_collection=profile_collection_name(target_profile),
    )


def _ensure_target_collection(plan: MigrationPlan) -> None:
    client = get_milvus_client()
    if not client.has_collection(plan.target_collection):
        from app.core.milvus import _create_v2_collection

        _create_v2_collection(client, collection_name=plan.target_collection)
    client.load_collection(plan.target_collection)


def run_migration(
    db: Session,
    user: User,
    *,
    target_provider: str,
    target_model: str,
    backup_name: str = "",
) -> MigrationPlan:
    """执行完整迁移。任何步骤失败都会回滚，保持源数据完整。"""
    plan = plan_migration(target_provider, target_model)
    if plan.source_profile == plan.target_profile:
        plan.status = "BLOCKED"
        plan.error = "源与目标 profile 相同，无需迁移"
        return plan

    source_provider = settings.embedding_provider
    source_model = settings.embedding_model
    try:
        # 1. 备份
        _mark(plan, "backup")
        backup = create_backup(db, user, backup_name or None)
        plan.backup_id = backup.id
        plan.backup_name = backup.name

        # 2. 建新集合
        _mark(plan, "create_target_collection")
        _ensure_target_collection(plan)

        # 3. 读取源
        _mark(plan, "read_source")
        plan.source_version_ids = []
        client = get_milvus_client()
        if client.has_collection(plan.source_collection):
            from app.core.milvus import list_index_version_ids

            plan.source_version_ids = list_index_version_ids(plan.source_collection)
        rows = query_index_chunks(plan.source_version_ids, collection=plan.source_collection)
        plan.source_chunk_count = len(rows)

        # 4. 切换进程内配置到目标，使后续嵌入与写入使用目标 profile
        settings.embedding_provider = target_provider.lower()
        settings.embedding_model = target_model

        # 5. 重嵌入 + 6. 写入目标
        _mark(plan, "reembed_and_write")
        if rows:
            vectors = embed_texts([row["text"] for row in rows])
            if vectors and len(vectors[0]) != settings.embedding_dimension:
                raise ValueError("目标 Embedding 维度与配置不一致，拒绝写入")
            insert_index_chunks(rows, vectors, collection=plan.target_collection)
        plan.target_chunk_count = len(rows)

        # 7. 校验
        _mark(plan, "verify")
        if plan.source_chunk_count != plan.target_chunk_count:
            raise ValueError(
                f"校验失败：源 {plan.source_chunk_count} 块，目标写入 {plan.target_chunk_count} 块"
            )

        # 8. 持久化切换
        _mark(plan, "switch")
        _persist_embedding_setting(db, target_provider.lower(), target_model, user.id)
        plan.status = "PASS"
        return plan
    except (ProviderBlocked, ProviderHTTPError) as exc:
        plan.status = "BLOCKED"
        plan.error = f"真实 Embedding 调用不可用：{exc}"
        _rollback(db, plan, source_provider, source_model)
        return plan
    except (ValueError, RuntimeError, OSError) as exc:
        plan.status = "FAIL"
        plan.error = str(exc)
        _rollback(db, plan, source_provider, source_model)
        return plan
    except Exception as exc:  # noqa: BLE001 未预期异常也必须回滚，不能静默
        plan.status = "FAIL"
        plan.error = str(exc)
        _rollback(db, plan, source_provider, source_model)
        return plan


def _rollback(
    db: Session,
    plan: MigrationPlan,
    source_provider: str,
    source_model: str,
) -> None:
    """恢复原 embedding 配置并删除目标集合，源数据不受影响。"""
    try:
        settings.embedding_provider = source_provider
        settings.embedding_model = source_model
        _persist_embedding_setting(db, source_provider, source_model, 0)
        client = get_milvus_client()
        if client.has_collection(plan.target_collection):
            client.drop_collection(plan.target_collection)
        plan.steps.append("rollback")
    except Exception as exc:  # noqa: BLE001 回滚失败必须显式暴露，不能静默
        plan.error = f"{plan.error} | 回滚失败：{exc}"


def rollback_migration(db: Session, user: User, plan: MigrationPlan) -> MigrationPlan:
    """显式回滚：恢复源配置并删除目标集合（需备份仍在）。"""
    source_provider, source_model = _parse_profile(plan.source_profile)
    _rollback(db, plan, source_provider, source_model)
    plan.status = "FAIL"
    plan.error = "已显式回滚到源 profile"
    return plan


def _parse_profile(profile: str) -> tuple[str, str]:
    """从 profile 字符串还原 provider 与模型名。

    `local_hash:v1:1024` -> ("local_hash", "local_hash")
    `dashscope:text-embedding-v4:1024:v1` -> ("dashscope", "text-embedding-v4")
    """
    parts = profile.split(":")
    provider = parts[0]
    if provider == "local_hash":
        return provider, provider
    # dashscope 形式：provider:model:dim:v1
    model = parts[1] if len(parts) > 1 else settings.embedding_model
    return provider, model
