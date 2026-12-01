"""R5 Provider 网关：真实/本地能力探测，绝不返回密钥明文。

统一状态机：
- state: NOT VERIFIED / CONFIGURED / CONNECTED / AUTHENTICATED / AVAILABLE /
  PASS / DEGRADED / BLOCKED / FAIL
- 每次探测记录 latency_ms、error_code、error_category、degraded、last_verified。
- 本地算法能力（local_hash / lexical）明确标注为确定性降级，不冒充云端语义模型。

连接测试策略：
- 仅做最小真实调用，不做批量或压测。
- 未配置凭据时返回 configured=False / state=BLOCKED，不伪装成连接成功。
- 任何异常都转换为带脱敏原因的状态，不向前端暴露堆栈。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from app.core.config import settings
from app.services.embedding import ProviderBlocked, embed_texts
from app.services.llm import LLMCallStats, complete_chat
from app.services.provider_errors import (
    ProviderHTTPError,
    ProviderStreamError,
    user_message,
)
from app.services.rerank import lexical_rerank, rerank

PROVIDER_TYPES = ("llm", "embedding", "rerank", "ocr", "judge")

# 连接测试只发起一次最小真实调用，控制成本与频率
_LLM_PROBE = "ping"
_EMBEDDING_PROBE = ["ping"]
_RERANK_PROBE_QUERY = "ping"
_RERANK_PROBE_DOCS = ["ping", "pong"]

_LOCAL_PROVIDERS = ("local_hash", "lexical", "local")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class ProviderStatus:
    provider_type: str
    provider: str
    configured: bool = False
    state: str = "NOT VERIFIED"
    model: str = ""
    capabilities: list[str] = field(default_factory=list)
    dimension: int | None = None
    detail: str = ""
    latency_ms: float | None = None
    error_code: str = ""
    error_category: str = ""
    degraded: bool = False
    degradation_note: str = ""
    last_verified: str = ""

    def as_dict(self) -> dict:
        return {
            "provider_type": self.provider_type,
            "provider": self.provider,
            "configured": self.configured,
            "state": self.state,
            "model": self.model,
            "capabilities": self.capabilities,
            "dimension": self.dimension,
            "detail": self.detail,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "error_category": self.error_category,
            "degraded": self.degraded,
            "degradation_note": self.degradation_note,
            "last_verified": self.last_verified,
        }

    def _set_error(self, code: str, latency_ms: float | None = None) -> None:
        self.error_code = code
        self.error_category = _category_of(code)
        self.state = "FAIL"
        self.detail = user_message(code)
        if latency_ms is not None:
            self.latency_ms = round(latency_ms, 3)


def _category_of(code: str) -> str:
    mapping = {
        "provider_auth": "auth",
        "provider_permission": "permission",
        "provider_quota": "quota",
        "provider_rate_limited": "rate_limit",
        "provider_endpoint": "endpoint",
        "provider_model": "model",
        "provider_timeout": "timeout",
        "provider_network": "network",
        "provider_invalid_response": "invalid_response",
        "provider_unavailable": "unavailable",
        "provider_blocked": "unavailable",
    }
    return mapping.get(code, "unknown")


def _credential_configured(provider_type: str) -> bool:
    if provider_type in ("llm", "embedding", "rerank"):
        return bool(settings.dashscope_api_key)
    # OCR / Judge 复用 DashScope 凭据与端点
    return bool(settings.dashscope_api_key)


def provider_is_local(provider: str) -> bool:
    return provider in _LOCAL_PROVIDERS


def llm_status() -> ProviderStatus:
    provider = settings.llm_provider.lower()
    status = ProviderStatus(
        provider_type="llm",
        provider=provider,
        configured=_credential_configured("llm"),
        model=settings.llm_model,
        capabilities=["streaming", "multi_turn", "function_calling"],
    )
    if provider_is_local(provider):
        status.state = "PASS"
        status.degraded = True
        status.degradation_note = "本地降级实现，非真实云端 LLM"
        status.detail = "本地降级实现，非真实云端 LLM"
        return status
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "CONFIGURED"
    status.detail = "凭据已配置，需通过连接测试验证"
    return status


def embedding_status() -> ProviderStatus:
    provider = settings.embedding_provider.lower()
    status = ProviderStatus(
        provider_type="embedding",
        provider=provider,
        configured=_credential_configured("embedding"),
        model=settings.embedding_model,
        capabilities=["batch", "dimension_consistency"],
        dimension=settings.embedding_dimension,
    )
    if provider_is_local(provider):
        status.state = "PASS"
        status.degraded = True
        status.degradation_note = "本地确定性哈希嵌入（模拟能力，非语义模型）"
        status.detail = "本地确定性哈希嵌入（模拟能力，非语义模型）"
        return status
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "CONFIGURED"
    status.detail = "凭据已配置，需通过连接测试验证"
    return status


def rerank_status() -> ProviderStatus:
    provider = settings.rerank_provider.lower()
    status = ProviderStatus(
        provider_type="rerank",
        provider=provider,
        configured=_credential_configured("rerank"),
        model=settings.rerank_model,
        capabilities=["cross_encoder"],
    )
    if provider_is_local(provider):
        status.state = "PASS"
        status.degraded = True
        status.degradation_note = "本地词法重排（确定性降级，非学习式模型）"
        status.detail = "本地词法重排（确定性降级，非学习式模型）"
        return status
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "CONFIGURED"
    status.detail = "凭据已配置，需通过连接测试验证"
    return status


def ocr_status() -> ProviderStatus:
    """OCR 能力：文档解析层提供，凭据沿用 DashScope。"""
    status = ProviderStatus(
        provider_type="ocr",
        provider=settings.llm_provider.lower(),
        configured=_credential_configured("ocr"),
        model=settings.llm_model,
        capabilities=["document_parsing"],
    )
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
    else:
        status.state = "CONFIGURED"
        status.detail = "凭据已配置，需通过文档解析验证"
    return status


def judge_status() -> ProviderStatus:
    """评估裁判：复用 LLM 能力，缺失凭据时明确 BLOCKED。"""
    status = ProviderStatus(
        provider_type="judge",
        provider=settings.llm_provider.lower(),
        configured=_credential_configured("judge"),
        model=settings.llm_model,
        capabilities=["faithfulness", "answer_relevancy", "citation_accuracy"],
    )
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置，Judge 指标不可用"
    else:
        status.state = "CONFIGURED"
        status.detail = "凭据已配置，需通过评估任务验证"
    return status


def all_providers() -> list[ProviderStatus]:
    return [llm_status(), embedding_status(), rerank_status(), ocr_status(), judge_status()]


def _probe_llm() -> ProviderStatus:
    status = llm_status()
    if provider_is_local(status.provider):
        status.last_verified = _now()
        return status
    if not status.configured:
        return status
    stats = LLMCallStats()
    started = time.perf_counter()
    try:
        answer = complete_chat(
            [{"role": "user", "content": _LLM_PROBE}],
            temperature=0.0,
            max_tokens=16,
            stats=stats,
        )
    except ProviderHTTPError as exc:
        status._set_error(exc.message, (time.perf_counter() - started) * 1000.0)
        return status
    except ProviderStreamError as exc:
        status._set_error(exc.code, (time.perf_counter() - started) * 1000.0)
        return status
    except (ProviderBlocked, ValueError) as exc:
        status.state = "FAIL"
        status.error_code = "provider_blocked"
        status.error_category = "unavailable"
        status.detail = str(exc)
        status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return status
    latency_ms = (time.perf_counter() - started) * 1000.0
    status.state = "PASS"
    status.last_verified = _now()
    status.latency_ms = round(latency_ms, 3)
    status.detail = (
        f"真实调用成功，返回长度 {len(answer or '')}，"
        f"尝试 {stats.attempts} 次，tokens {stats.total_tokens}"
    )
    if stats.degraded:
        status.degraded = True
        status.degradation_note = f"经过 {stats.attempts} 次尝试后成功"
    return status


def _probe_embedding() -> ProviderStatus:
    status = embedding_status()
    if provider_is_local(status.provider) or not status.configured:
        status.last_verified = _now()
        return status
    started = time.perf_counter()
    try:
        vectors = embed_texts(_EMBEDDING_PROBE)
    except ProviderBlocked as exc:
        status.state = "FAIL"
        status.error_code = "provider_blocked"
        status.error_category = "unavailable"
        status.detail = str(exc)
        status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return status
    except ProviderHTTPError as exc:
        status._set_error(exc.message, (time.perf_counter() - started) * 1000.0)
        return status
    if not vectors or len(vectors[0]) != settings.embedding_dimension:
        status.state = "FAIL"
        status.error_code = "provider_invalid_response"
        status.error_category = "invalid_response"
        status.detail = "返回向量维度与配置不一致"
        status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return status
    status.state = "PASS"
    status.last_verified = _now()
    status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    status.detail = f"真实调用成功，维度 {len(vectors[0])}"
    return status


def _probe_rerank() -> ProviderStatus:
    status = rerank_status()
    if provider_is_local(status.provider) or not status.configured:
        status.last_verified = _now()
        return status
    started = time.perf_counter()
    try:
        rerank(_RERANK_PROBE_QUERY, _RERANK_PROBE_DOCS, top_n=len(_RERANK_PROBE_DOCS))
    except ProviderBlocked as exc:
        status.state = "FAIL"
        status.error_code = "provider_blocked"
        status.error_category = "unavailable"
        status.detail = str(exc)
        status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return status
    except ProviderHTTPError as exc:
        status._set_error(exc.message, (time.perf_counter() - started) * 1000.0)
        return status
    status.state = "PASS"
    status.last_verified = _now()
    status.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    status.detail = "真实调用成功"
    return status


def probe(provider_type: str) -> ProviderStatus:
    """对指定 Provider 执行一次最小真实连接测试。"""
    if provider_type == "llm":
        return _probe_llm()
    if provider_type == "embedding":
        return _probe_embedding()
    if provider_type == "rerank":
        return _probe_rerank()
    if provider_type == "ocr":
        status = ocr_status()
        status.last_verified = _now()
        return status
    if provider_type == "judge":
        status = judge_status()
        status.last_verified = _now()
        return status
    raise ValueError(f"未知 Provider 类型: {provider_type}")


def probe_all() -> list[ProviderStatus]:
    return [_probe_llm(), _probe_embedding(), _probe_rerank(), ocr_status(), judge_status()]


def lexical_probe_rerank() -> list[tuple[int, str]]:
    """暴露本地重排能力，供连接测试在降级场景下验证链路可用。"""
    return lexical_rerank(_RERANK_PROBE_QUERY, _RERANK_PROBE_DOCS)