"""R5 配置服务：受控白名单的运行时配置覆盖 + 安全状态读取。

安全红线：
- 只允许写入白名单内的参数，服务端敏感环境变量绝不落地、绝不返回明文。
- Embedding 维度等影响既有索引的参数标记 requires_restart，不在运行时直接生效。
- 恢复默认值必须显式二次确认。
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import api_error
from app.models.settings import AppSetting
from app.models.user import User


@dataclass(frozen=True)
class SettingSpec:
    key: str
    attr: str
    type: str
    default: object
    description: str
    minimum: float | None = None
    maximum: float | None = None
    apply_live: bool = True
    restart_required: bool = False
    group: str = "retrieval"


_INT = "int"
_FLOAT = "float"
_BOOL = "bool"
_STR = "str"


CATALOG: dict[str, dict[str, SettingSpec]] = {
    "retrieval": {
        "retrieve_top_k": SettingSpec(
            "retrieve_top_k", "retrieve_top_k", _INT, 12, "召回条数", 1, 50, group="retrieval"
        ),
        "rerank_top_n": SettingSpec(
            "rerank_top_n", "rerank_top_n", _INT, 6, "重排后保留条数", 1, 20, group="retrieval"
        ),
        "dense_weight": SettingSpec(
            "dense_weight", "dense_weight", _FLOAT, 1.0, "稠密检索权重", 0.0, 5.0, group="retrieval"
        ),
        "sparse_weight": SettingSpec(
            "sparse_weight", "sparse_weight", _FLOAT, 1.0, "稀疏检索权重", 0.0, 5.0, group="retrieval"
        ),
        "rrf_k": SettingSpec(
            "rrf_k", "rrf_k", _INT, 60, "RRF 平滑常数", 1, 1000, group="retrieval"
        ),
        "max_context_chars": SettingSpec(
            "max_context_chars", "max_context_chars", _INT, 8000, "上下文最大字符数", 500, 60000,
            group="retrieval",
        ),
        "cache_ttl_seconds": SettingSpec(
            "cache_ttl_seconds", "cache_ttl_seconds", _INT, 86400, "语义缓存有效期（秒）", 0, 31536000,
            group="retrieval",
        ),
        "cache_threshold": SettingSpec(
            "cache_threshold", "cache_threshold", _FLOAT, 0.92, "语义缓存命中阈值", 0.0, 1.0,
            group="retrieval",
        ),
    },
    "chunk": {
        "chunk_size": SettingSpec(
            "chunk_size", "chunk_size", _INT, 500, "分块字符数", 100, 4000, group="chunk"
        ),
        "chunk_overlap": SettingSpec(
            "chunk_overlap", "chunk_overlap", _INT, 50, "分块重叠字符数", 0, 1000, group="chunk"
        ),
        "min_chunk_chars": SettingSpec(
            "min_chunk_chars", "min_chunk_chars", _INT, 20, "最小块长度", 1, 2000, group="chunk"
        ),
        "embedding_batch_size": SettingSpec(
            "embedding_batch_size", "embedding_batch_size", _INT, 16, "嵌入批大小", 1, 128,
            group="chunk",
        ),
    },
    "model": {
        "llm_model": SettingSpec(
            "llm_model", "llm_model", _STR, "qwen-plus", "LLM 模型名称", group="model"
        ),
        "embedding_model": SettingSpec(
            "embedding_model", "embedding_model", _STR, "text-embedding-v4", "嵌入模型名称",
            group="model",
        ),
        "rerank_model": SettingSpec(
            "rerank_model", "rerank_model", _STR, "gte-rerank-v2", "重排模型名称", group="model"
        ),
        "llm_timeout_seconds": SettingSpec(
            "llm_timeout_seconds", "llm_timeout_seconds", _FLOAT, 120.0, "LLM 超时（秒）", 1.0, 600.0,
            group="model",
        ),
        "embedding_timeout_seconds": SettingSpec(
            "embedding_timeout_seconds", "embedding_timeout_seconds", _FLOAT, 120.0,
            "嵌入超时（秒）", 1.0, 600.0, group="model",
        ),
        "rerank_timeout_seconds": SettingSpec(
            "rerank_timeout_seconds", "rerank_timeout_seconds", _FLOAT, 60.0,
            "重排超时（秒）", 1.0, 600.0, group="model",
        ),
        "agent_max_steps": SettingSpec(
            "agent_max_steps", "agent_max_steps", _INT, 4, "Agent 最大步数", 1, 20, group="model"
        ),
        "agent_max_tool_calls": SettingSpec(
            "agent_max_tool_calls", "agent_max_tool_calls", _INT, 8, "Agent 最大工具调用数", 1, 50,
            group="model",
        ),
        "agent_timeout_seconds": SettingSpec(
            "agent_timeout_seconds", "agent_timeout_seconds", _FLOAT, 90.0, "Agent 超时（秒）",
            1.0, 600.0, group="model",
        ),
    },
    "graph": {
        "graph_enabled": SettingSpec(
            "graph_enabled", "graph_enabled", _BOOL, True, "是否启用 Graph RAG", group="graph"
        ),
        "graph_max_hops": SettingSpec(
            "graph_max_hops", "graph_max_hops", _INT, 2, "图谱最大跳数", 0, 6, group="graph"
        ),
        "graph_max_candidates": SettingSpec(
            "graph_max_candidates", "graph_max_candidates", _INT, 20, "图谱候选上限", 1, 200,
            group="graph",
        ),
    },
}

# 需要重启才生效、且不得在运行时直接修改的参数
RESTART_ONLY = {"embedding_dimension", "embedding_provider", "llm_provider", "rerank_provider"}


def _coerce(spec: SettingSpec, value: object) -> object:
    try:
        if spec.type == _INT:
            out = int(value)
        elif spec.type == _FLOAT:
            out = float(value)
        elif spec.type == _BOOL:
            if isinstance(value, bool):
                out = value
            elif isinstance(value, str):
                out = value.strip().lower() in ("1", "true", "yes", "on")
            else:
                out = bool(value)
        else:
            out = str(value)
    except (TypeError, ValueError) as exc:
        raise api_error(400, "invalid_setting_type", f"参数 {spec.key} 类型不合法") from exc
    if spec.minimum is not None and out < spec.minimum:
        raise api_error(400, "setting_out_of_range", f"参数 {spec.key} 不能小于 {spec.minimum}")
    if spec.maximum is not None and out > spec.maximum:
        raise api_error(400, "setting_out_of_range", f"参数 {spec.key} 不能大于 {spec.maximum}")
    if spec.type == _STR and not out.strip():
        raise api_error(400, "invalid_setting_type", f"参数 {spec.key} 不能为空")
    return out


def _load_overrides(db: Session, namespace: str) -> dict[str, AppSetting]:
    rows = db.scalars(select(AppSetting).where(AppSetting.namespace == namespace)).all()
    return {row.key: row for row in rows}


def _effective(spec: SettingSpec, override: AppSetting | None) -> object:
    if override is not None:
        try:
            return json.loads(override.value_json)
        except (json.JSONDecodeError, TypeError):
            pass
    return getattr(settings, spec.attr, spec.default)


def _setting_out(spec: SettingSpec, override: AppSetting | None) -> dict:
    return {
        "key": spec.key,
        "group": spec.group,
        "type": spec.type,
        "value": _effective(spec, override),
        "default": spec.default,
        "source": "override" if override else "server",
        "description": spec.description,
        "minimum": spec.minimum,
        "maximum": spec.maximum,
        "apply_live": spec.apply_live,
        "restart_required": spec.restart_required,
    }


def list_group(db: Session, group: str) -> list[dict]:
    if group not in CATALOG:
        raise api_error(404, "setting_group_not_found", f"配置分组 {group} 不存在")
    overrides = _load_overrides(db, group)
    return [_setting_out(spec, overrides.get(spec.key)) for spec in CATALOG[group].values()]


def read_all(db: Session) -> dict[str, list[dict]]:
    return {group: list_group(db, group) for group in CATALOG}


def update_group(db: Session, user: User, group: str, changes: dict) -> list[dict]:
    if group not in CATALOG:
        raise api_error(404, "setting_group_not_found", f"配置分组 {group} 不存在")
    if not isinstance(changes, dict):
        raise api_error(400, "invalid_payload", "请求体需为键值对")

    unknown = [key for key in changes if key not in CATALOG[group]]
    if unknown:
        raise api_error(400, "unknown_setting", f"不支持的配置项: {', '.join(sorted(unknown))}")

    overrides = _load_overrides(db, group)
    if group == "chunk":
        # 交叉校验：chunk_overlap >= chunk_size 会让 RecursiveCharacterTextSplitter
        # 在入库时抛 ValueError，用户只看到"解析失败"却不知道是配置问题。
        def _effective_value(key: str) -> int:
            row = overrides.get(key)
            spec = CATALOG[group][key]
            source = (
                json.loads(row.value_json)
                if row is not None
                else getattr(settings, spec.attr, spec.default)
            )
            try:
                return int(source)
            except (TypeError, ValueError):
                return int(spec.default)

        planned = {key: _effective_value(key) for key in ("chunk_size", "chunk_overlap")}
        for key, raw_value in changes.items():
            if key in planned:
                planned[key] = int(_coerce(CATALOG[group][key], raw_value))
        if planned["chunk_overlap"] >= planned["chunk_size"]:
            raise api_error(
                400,
                "invalid_chunk_config",
                f"chunk_overlap({planned['chunk_overlap']}) 必须小于 chunk_size({planned['chunk_size']})",
            )
    for key, raw in changes.items():
        spec = CATALOG[group][key]
        value = _coerce(spec, raw)
        row = overrides.get(key)
        if row is None:
            row = AppSetting(namespace=group, key=key, value_json=json.dumps(value), updated_by=user.id)
            db.add(row)
            overrides[key] = row
        else:
            row.value_json = json.dumps(value)
            row.updated_by = user.id
        # 仅在允许运行时生效的参数上直接作用于进程内配置
        if spec.apply_live:
            setattr(settings, spec.attr, value)
    db.commit()
    return list_group(db, group)


def reset_group(db: Session, user: User, group: str, confirm: bool) -> dict:
    if group not in CATALOG:
        raise api_error(404, "setting_group_not_found", f"配置分组 {group} 不存在")
    if not confirm:
        raise api_error(
            400, "confirmation_required", "恢复默认值需要二次确认，请设置 confirm=true"
        )
    rows = db.scalars(select(AppSetting).where(AppSetting.namespace == group)).all()
    for spec in CATALOG[group].values():
        if spec.apply_live:
            setattr(settings, spec.attr, spec.default)
    for row in rows:
        db.delete(row)
    db.commit()
    return {"group": group, "reset_count": len(rows), "items": list_group(db, group)}


def apply_runtime_overrides(rows) -> int:
    """Apply persisted ``AppSetting`` rows to the live settings object.

    Called once at startup so runtime changes survive a restart instead of
    silently reverting to the ``.env`` values while the UI still shows them.
    """
    by_group: dict[str, dict[str, object]] = {}
    for row in rows:
        specs = CATALOG.get(row.namespace)
        if not specs or row.key not in specs:
            continue
        spec = specs[row.key]
        if not spec.apply_live:
            continue
        try:
            by_group.setdefault(row.namespace, {})[row.key] = json.loads(row.value_json)
        except (json.JSONDecodeError, TypeError):
            continue
    applied = 0
    for group, values in by_group.items():
        for key, value in values.items():
            spec = CATALOG[group][key]
            try:
                setattr(settings, spec.attr, _coerce(spec, value))
                applied += 1
            except Exception:  # noqa: BLE001 invalid stored value must not block startup
                continue
    return applied


def apply_provider_overrides(rows) -> int:
    """Re-apply the provider/model switch recorded by the admin APIs."""
    applied = 0
    for row in rows:
        if row.namespace != "provider":
            continue
        try:
            payload = json.loads(row.value_json)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(payload, dict):
            continue
        provider = str(payload.get("provider") or "").strip()
        model = str(payload.get("model") or "").strip()
        provider_attrs = {
            "llm": "llm_provider",
            "embedding": "embedding_provider",
            "rerank": "rerank_provider",
        }
        model_attrs = {
            "llm": "llm_model",
            "embedding": "embedding_model",
            "rerank": "rerank_model",
        }
        attr_provider = provider_attrs.get(row.key)
        attr_model = model_attrs.get(row.key)
        if attr_provider and provider:
            setattr(settings, attr_provider, provider)
            applied += 1
        if attr_model and model:
            setattr(settings, attr_model, model)
            applied += 1
    return applied


def server_info() -> dict:
    """系统基本配置（只读，不包含任何密钥）。"""
    return {
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "app_env": settings.app_env,
        "app_host": settings.app_host,
        "app_port": settings.app_port,
        "log_level": settings.log_level,
        "index_collection": settings.index_collection,
        "milvus_db_path": settings.milvus_db_abs,
        "sqlite_path": settings.sqlite_abs,
        "upload_dir": settings.upload_abs,
        "backup_dir": settings.backup_abs,
        "max_upload_bytes": settings.max_upload_bytes,
        "allowed_extensions": sorted(settings.allowed_extension_set),
    }


def security_info() -> dict:
    """安全参数状态：只返回状态与非敏感值，绝不返回密钥明文。"""
    return {
        "jwt_secret_configured": bool(settings.jwt_secret),
        "jwt_secret_length_ok": len(settings.jwt_secret) >= 32,
        "jwt_expire_minutes": settings.jwt_expire_minutes,
        "admin_username": settings.admin_username,
        "auto_bootstrap_admin": settings.auto_bootstrap_admin,
        "cors_origin_count": len(settings.cors_origin_list),
        "dashscope_api_key_configured": bool(settings.dashscope_api_key),
        "sensitive_env_writable": False,
        "note": "服务端敏感环境变量不可通过接口修改，也不返回明文。",
    }


USER_PREFERENCE_SPECS = {
    "theme": SettingSpec("theme", "theme", _STR, "light", "界面主题", group="user"),
    "default_top_k": SettingSpec(
        "default_top_k", "default_top_k", _INT, 12, "默认召回条数", 1, 50, group="user"
    ),
    "page_size": SettingSpec("page_size", "page_size", _INT, 20, "默认分页大小", 1, 100, group="user"),
}


def _user_key(user_id: int, name: str) -> str:
    return f"{user_id}:{name}"


def read_user_preferences(db: Session, user: User) -> list[dict]:
    overrides = {
        row.key: row
        for row in db.scalars(select(AppSetting).where(AppSetting.namespace == "user")).all()
        if row.key.startswith(f"{user.id}:")
    }
    out: list[dict] = []
    for spec in USER_PREFERENCE_SPECS.values():
        row = overrides.get(_user_key(user.id, spec.key))
        out.append(
            {
                "key": spec.key,
                "type": spec.type,
                "value": (
                    json.loads(row.value_json) if row else spec.default
                ),
                "default": spec.default,
                "minimum": spec.minimum,
                "maximum": spec.maximum,
                "description": spec.description,
            }
        )
    return out


def update_user_preferences(db: Session, user: User, changes: dict) -> list[dict]:
    unknown = [key for key in changes if key not in USER_PREFERENCE_SPECS]
    if unknown:
        raise api_error(400, "unknown_setting", f"不支持的用户配置项: {', '.join(sorted(unknown))}")
    for key, raw in changes.items():
        spec = USER_PREFERENCE_SPECS[key]
        value = _coerce(spec, raw)
        row_key = _user_key(user.id, key)
        existing = db.scalar(
            select(AppSetting).where(AppSetting.namespace == "user", AppSetting.key == row_key)
        )
        if existing is None:
            db.add(AppSetting(namespace="user", key=row_key, value_json=json.dumps(value), updated_by=user.id))
        else:
            existing.value_json = json.dumps(value)
            existing.updated_by = user.id
    db.commit()
    return read_user_preferences(db, user)


def reset_user_preferences(db: Session, user: User, confirm: bool) -> list[dict]:
    if not confirm:
        raise api_error(400, "confirmation_required", "恢复默认值需要二次确认，请设置 confirm=true")
    db.execute(
        delete(AppSetting).where(AppSetting.namespace == "user", AppSetting.key.like(f"{user.id}:%"))
    )
    db.commit()
    return read_user_preferences(db, user)
