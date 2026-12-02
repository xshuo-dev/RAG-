"""R5 模型与 Provider 管理路由：列表、详情、模型目录、连接测试、受控切换。

安全红线：任何响应都绝不返回完整 API Key，只返回是否已配置与脱敏状态。
"""
from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import api_error
from app.core.milvus import active_collection, list_index_version_ids
from app.core.security import get_current_user, require_admin
from app.models.knowledge import ChunkRecord
from app.models.settings import AppSetting
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.management import (
    ModelListResponse,
    ModelOut,
    ProbeRequest,
    ProbeResponse,
    ProviderListResponse,
    ProviderOut,
    ProviderProbeListResponse,
    ProviderProbeOut,
    ProviderSwitchIn,
)
from app.services import provider_gateway as gw
from app.services.embedding import embedding_profile
from app.services.provider_probe_store import (
    is_stale,
    latest_probe_map,
    probe_history,
    record_probe,
)
from app.services.rerank import rerank_circuit_status, rerank_reset

router = APIRouter(prefix="/api/models", tags=["模型管理"])

# 受支持的 Provider 及可选模型目录（仅非敏感元数据）
MODEL_CATALOG: dict[str, dict[str, list[str]]] = {
    "llm": {
        "providers": ["dashscope", "deepseek"],
        "models": [
            "qwen-plus",
            "qwen-turbo",
            "qwen-max",
            "qwen-long",
            "qwen3-max",
            "deepseek-chat",
            "deepseek-reasoner",
        ],
        "capabilities": ["streaming", "multi_turn", "function_calling", "json_mode"],
    },
    "embedding": {
        "providers": ["dashscope", "local_hash"],
        "models": [
            "text-embedding-v4",
            "text-embedding-v3",
            "text-embedding-v2",
            "text-embedding-v1",
            "local_hash",
        ],
        "capabilities": ["batch", "dimension_consistency"],
    },
    "rerank": {
        "providers": ["dashscope", "lexical"],
        "models": ["gte-rerank-v2", "gte-rerank", "lexical"],
        "capabilities": ["cross_encoder"],
    },
    "ocr": {
        "providers": ["dashscope"],
        "models": ["qwen-vl-plus", "qwen-vl-max"],
        "capabilities": ["document_parsing", "image_understanding"],
    },
    "judge": {
        "providers": ["dashscope"],
        "models": ["qwen-plus", "qwen-max"],
        "capabilities": ["faithfulness", "answer_relevancy", "citation_accuracy"],
    },
}

# Provider 类型 -> 当前生效的 provider 配置属性（固定 DashScope 的类型不在此表）
_PROVIDER_ATTR = {
    "llm": "llm_provider",
    "embedding": "embedding_provider",
    "rerank": "rerank_provider",
}

# Provider 类型 -> 当前生效的模型配置属性
_MODEL_ATTR = {
    "llm": "llm_model",
    "embedding": "embedding_model",
    "rerank": "rerank_model",
    "ocr": "ocr_model",
    "judge": "judge_model",
}

# OCR / Judge 固定使用 DashScope，不随 LLM_PROVIDER 切换
_FIXED_PROVIDER = {"ocr": "dashscope", "judge": "dashscope"}


def _current_provider(provider_type: str) -> str:
    if provider_type in _FIXED_PROVIDER:
        return _FIXED_PROVIDER[provider_type]
    return getattr(settings, _PROVIDER_ATTR[provider_type])


def _current_model(provider_type: str) -> str:
    if provider_type == "llm" and settings.llm_provider.strip().lower() == "deepseek":
        return settings.deepseek_model
    # 本地确定性能力不是云端模型，目录中不应把云端模型标记为“当前启用”
    if provider_type == "embedding" and settings.embedding_provider.strip().lower() == "local_hash":
        return "local_hash"
    if provider_type == "rerank" and settings.rerank_provider.strip().lower() == "lexical":
        return "lexical"
    return getattr(settings, _MODEL_ATTR[provider_type])


def _model_provider(provider_type: str, model: str) -> str:
    if provider_type == "llm":
        return "deepseek" if model.startswith("deepseek") else "dashscope"
    if provider_type == "embedding":
        return "local_hash" if model == "local_hash" else "dashscope"
    if provider_type == "rerank":
        return "lexical" if model == "lexical" else "dashscope"
    return _current_provider(provider_type)


def _provider_configured(provider_type: str, provider: str, fallback: bool) -> bool:
    """模型目录按模型所属 Provider 判定凭据，避免 DeepSeek Key 让 qwen 模型显示“已配置”。"""
    if provider in ("local_hash", "lexical", "local"):
        return False
    if provider == "deepseek":
        return bool(settings.deepseek_api_key.strip())
    if provider == "dashscope":
        return bool(settings.dashscope_api_key.strip())
    if provider_type != "llm":
        return fallback
    return bool(settings.dashscope_api_key.strip())


def _vector_index_is_empty(db: Session) -> bool:
    """判断"切换 Embedding 会不会丢东西"。

    只看 Milvus 不够：Milvus 空、SQLite 里仍有 active chunk 说明索引已经不一致，
    此时放行切换会把坏状态固化。两边都空才允许直接切换。
    """
    if list_index_version_ids(active_collection()):
        return False
    from sqlalchemy import func

    active_chunks = db.scalar(
        select(func.count()).select_from(ChunkRecord).where(ChunkRecord.active.is_(True))
    ) or 0
    return active_chunks == 0


def _probe_out(record) -> ProviderProbeOut:
    checked = record.checked_at.strftime("%Y-%m-%d %H:%M:%S") if record.checked_at else ""
    return ProviderProbeOut(
        id=record.id,
        provider_type=record.provider_type,
        provider=record.provider,
        model=record.model,
        endpoint=record.endpoint,
        state=record.state,
        configured=record.configured,
        degraded=record.degraded,
        error_code=record.error_code,
        error_category=record.error_category,
        latency_ms=record.latency_ms,
        response_status=record.response_status,
        safe_message=record.safe_message,
        request_id=record.request_id,
        checked_at=checked,
        stale=is_stale(record),
    )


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


def _provider_out(status: gw.ProviderStatus) -> ProviderOut:
    return ProviderOut(
        provider_type=status.provider_type,
        provider=status.provider,
        configured=status.configured,
        state=status.state,
        model=status.model,
        capabilities=status.capabilities,
        dimension=status.dimension,
        detail=status.detail,
        latency_ms=status.latency_ms,
        error_code=status.error_code,
        error_category=status.error_category,
        degraded=status.degraded,
        degradation_note=status.degradation_note,
        last_verified=status.last_verified,
    )


def _status_for(provider_type: str) -> gw.ProviderStatus:
    for status in gw.all_providers():
        if status.provider_type == provider_type:
            return status
    raise api_error(404, "provider_not_found", f"未知的 Provider 类型: {provider_type}")


@router.get("/providers", response_model=ProviderListResponse)
def list_providers(
    _: Annotated[User, Depends(get_current_user)],
):
    items = [_provider_out(status) for status in gw.all_providers()]
    return ProviderListResponse(total=len(items), items=items)


@router.get("/providers/probes", response_model=ProviderProbeListResponse)
def list_provider_probes(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    provider_type: str = "",
    provider: str = "",
    state: str = "",
    limit: int = 50,
):
    """Probe 历史记录：只读、脱敏，按时间倒序。"""
    if provider_type and provider_type not in MODEL_CATALOG:
        raise api_error(404, "provider_not_found", f"未知的 Provider 类型: {provider_type}")
    safe_limit = max(1, min(limit, 200))
    records = probe_history(
        db,
        provider_type=provider_type or None,
        provider=provider or None,
        state=state or None,
        limit=safe_limit,
    )
    items = [_probe_out(record) for record in records]
    return ProviderProbeListResponse(total=len(items), items=items)


@router.get("/providers/probes/latest", response_model=ProviderProbeListResponse)
def list_latest_provider_probes(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """每种能力最近一次 Probe；失败记录优先于更早的成功记录。"""
    records = sorted(
        latest_probe_map(db).values(),
        key=lambda item: item.checked_at,
        reverse=True,
    )
    items = [_probe_out(record) for record in records]
    return ProviderProbeListResponse(total=len(items), items=items)


@router.get("/providers/{provider_type}", response_model=ProviderOut)
def provider_detail(provider_type: str, _: Annotated[User, Depends(get_current_user)]):
    return _provider_out(_status_for(provider_type))


@router.get("/catalog", response_model=ModelListResponse)
def model_catalog(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    provider_type: str = "llm",
):
    """模型目录：列出各 Provider 可选模型、能力与当前启用情况（不含密钥）。"""
    if provider_type not in MODEL_CATALOG:
        raise api_error(404, "provider_not_found", f"未知的 Provider 类型: {provider_type}")
    entry = MODEL_CATALOG[provider_type]
    status = _status_for(provider_type)
    current_provider = _current_provider(provider_type)
    current_model = _current_model(provider_type)
    latest = latest_probe_map(db, provider_type=provider_type)
    latest_record = latest.get(provider_type)
    items = []
    for model in entry["models"]:
        provider = _model_provider(provider_type, model)
        credential_configured = _provider_configured(provider_type, provider, status.configured)
        probe = latest_record if latest_record and latest_record.model == model else None
        probe_stale = is_stale(probe) if probe is not None else False
        if provider in ("local_hash", "lexical", "local"):
            model_state = "DEGRADED"
        elif not credential_configured:
            model_state = "BLOCKED"
        elif probe is not None and not probe_stale:
            model_state = probe.state
        else:
            model_state = "CONFIGURED"
        items.append(
            ModelOut(
                name=model,
                provider_type=provider_type,
                model=model,
                provider=provider,
                current=model == current_model and provider == current_provider,
                configured=credential_configured,
                credential_provider=provider,
                credential_configured=credential_configured,
                capabilities=entry["capabilities"],
                dimension=status.dimension,
                status=model_state,
                degraded=bool(probe.degraded) if probe is not None else provider in ("local_hash", "lexical"),
                needs_probe=probe is None or probe_stale,
                last_probe_state=probe.state if probe is not None else "",
                last_probe_at=probe.checked_at.strftime("%Y-%m-%d %H:%M:%S") if probe else "",
                last_probe_latency_ms=probe.latency_ms if probe is not None else None,
                last_probe_error_code=probe.error_code if probe is not None else "",
                last_probe_response_status=probe.response_status if probe is not None else None,
                last_probe_stale=probe_stale,
            )
        )
    return ModelListResponse(total=len(items), items=items)


@router.get("/providers/rerank/circuit")
def rerank_circuit(_: Annotated[User, Depends(get_current_user)]):
    """Rerank 熔断只读状态：冷却期内检索直接走 lexical，不请求外部服务。"""
    return rerank_circuit_status()


@router.post("/providers/rerank/reset")
def reset_rerank_circuit(
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """手动关闭 Rerank 熔断（仅管理员）；下一次检索会重新发起真实探测。"""
    state = rerank_reset()
    _audit(db, request, user, "models.provider.rerank.circuit_reset", "provider", "rerank")
    return state


@router.post("/providers/probe", response_model=ProbeResponse)
def probe_provider(
    payload: ProbeRequest,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """对指定 Provider 执行一次最小连接测试（仅管理员）；未配置凭据时保持 BLOCKED。"""
    if payload.provider_type not in MODEL_CATALOG:
        raise api_error(404, "provider_not_found", f"未知的 Provider 类型: {payload.provider_type}")
    status = gw.probe(payload.provider_type)
    record = record_probe(db, status)
    _audit(db, request, user, f"models.provider.probe.{payload.provider_type}", "provider", payload.provider_type)
    return ProbeResponse(
        status=status.state,
        provider_type=status.provider_type,
        state=status.state,
        configured=status.configured,
        detail=status.detail,
        latency_ms=status.latency_ms,
        error_code=status.error_code,
        error_category=status.error_category,
        degraded=status.degraded,
        degradation_note=status.degradation_note,
        last_verified=status.last_verified,
        probe=_probe_out(record),
    )


@router.post("/providers/switch", response_model=ProviderOut)
def switch_provider(
    payload: ProviderSwitchIn,
    user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """受控切换 Provider（仅管理员）。Embedding 切换需确认重建索引，维度不可变更。"""
    if payload.provider_type not in MODEL_CATALOG:
        raise api_error(404, "provider_not_found", f"未知的 Provider 类型: {payload.provider_type}")
    entry = MODEL_CATALOG[payload.provider_type]
    if payload.provider not in entry["providers"]:
        raise api_error(400, "unsupported_provider", f"该类型不支持 Provider: {payload.provider}")

    attr_provider = _PROVIDER_ATTR.get(payload.provider_type)
    attr_model = _MODEL_ATTR[payload.provider_type]

    # OCR / Judge 固定使用 DashScope，不允许切换到其它 Provider
    if attr_provider is None and payload.provider != _FIXED_PROVIDER[payload.provider_type]:
        raise api_error(
            400,
            "fixed_provider",
            f"{payload.provider_type} 固定使用 {_FIXED_PROVIDER[payload.provider_type]}，不支持切换。",
        )

    # Embedding：只要 embedding profile 会变（provider 或 model 任一变化），向量空间就变了。
    # 此时直接切换会让检索落到一个空集合、静默返回 0 命中，必须走迁移流程重建索引。
    is_embedding = payload.provider_type == "embedding"
    if is_embedding:
        target_provider = payload.provider or settings.embedding_provider
        target_model = payload.model or settings.embedding_model
        current_profile = embedding_profile()
        target_profile = (
            f"local_hash:v1:{settings.embedding_dimension}"
            if target_provider == "local_hash"
            else f"{target_provider}:{target_model}:{settings.embedding_dimension}:v1"
        )
        if target_profile != current_profile and not _vector_index_is_empty(db):
            raise api_error(
                409,
                "embedding_switch_requires_reindex",
                "切换 Embedding Provider/模型会改变向量空间，既有索引将无法命中。"
                "请使用 embedding 迁移接口重建索引后再切换。",
                {"current_profile": current_profile, "target_profile": target_profile},
            )
    if payload.model and payload.model not in entry["models"]:
        raise api_error(400, "unknown_model", f"未知的模型: {payload.model}")
    if payload.provider == "deepseek" and payload.model and not payload.model.startswith("deepseek"):
        raise api_error(400, "provider_model_mismatch", "DeepSeek 不支持该模型名称。")

    if attr_provider is not None:
        setattr(settings, attr_provider, payload.provider)
    if payload.model:
        setattr(settings, attr_model, payload.model)

    # 记录切换意图便于审计与重启追溯（不含任何密钥）
    value = {"provider": payload.provider, "model": payload.model, "switched_by": user.username}
    row = db.scalar(
        select(AppSetting).where(AppSetting.namespace == "provider", AppSetting.key == payload.provider_type)
    )
    if row is None:
        db.add(
            AppSetting(
                namespace="provider",
                key=payload.provider_type,
                value_json=json.dumps(value),
                updated_by=user.id,
            )
        )
    else:
        row.value_json = json.dumps(value)
        row.updated_by = user.id
    db.commit()

    _audit(db, request, user, f"models.provider.switch.{payload.provider_type}", "provider", payload.provider)
    return _provider_out(_status_for(payload.provider_type))
