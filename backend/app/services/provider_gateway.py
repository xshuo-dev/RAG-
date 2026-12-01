"""R5 Provider 网关：真实/本地能力探测，绝不返回密钥明文。

连接测试策略：
- 仅做最小真实调用，不做批量或压测。
- 未配置凭据时返回 configured=False，不伪装成连接成功。
- 任何异常都转换为带脱敏原因的状态，不向前端暴露堆栈。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.core.config import settings
from app.services.embedding import ProviderBlocked, embed_texts
from app.services.llm import complete_chat
from app.services.provider_errors import ProviderHTTPError, ProviderStreamError
from app.services.rerank import lexical_rerank, rerank

PROVIDER_TYPES = ("llm", "embedding", "rerank", "ocr", "judge")

# 连接测试只发起一次最小真实调用，控制成本与频率
_LLM_PROBE = "ping"
_EMBEDDING_PROBE = ["ping"]
_RERANK_PROBE_QUERY = "ping"
_RERANK_PROBE_DOCS = ["ping", "pong"]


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
        }


def _credential_configured(provider_type: str) -> bool:
    if provider_type in ("llm", "embedding", "rerank"):
        return bool(settings.dashscope_api_key)
    # OCR / Judge 复用 DashScope 凭据与端点
    return bool(settings.dashscope_api_key)


def llm_status() -> ProviderStatus:
    provider = settings.llm_provider.lower()
    status = ProviderStatus(
        provider_type="llm",
        provider=provider,
        configured=_credential_configured("llm"),
        model=settings.llm_model,
        capabilities=["streaming", "multi_turn", "function_calling"],
    )
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "NOT VERIFIED"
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
    if provider == "local_hash":
        status.state = "PASS"
        status.detail = "本地确定性哈希嵌入（模拟能力，非语义模型）"
        return status
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "NOT VERIFIED"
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
    if provider == "lexical":
        status.state = "PASS"
        status.detail = "本地词法重排（确定性降级，非学习式模型）"
        return status
    if not status.configured:
        status.state = "BLOCKED"
        status.detail = "DASHSCOPE_API_KEY 未配置"
        return status
    status.state = "NOT VERIFIED"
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
        status.state = "NOT VERIFIED"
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
        status.state = "NOT VERIFIED"
        status.detail = "凭据已配置，需通过评估任务验证"
    return status


def all_providers() -> list[ProviderStatus]:
    return [llm_status(), embedding_status(), rerank_status(), ocr_status(), judge_status()]


def _probe_llm() -> ProviderStatus:
    status = llm_status()
    if not status.configured:
        return status
    try:
        answer = complete_chat(
            [{"role": "user", "content": _LLM_PROBE}],
            temperature=0.0,
            max_tokens=16,
        )
    except ProviderHTTPError as exc:
        status.state = "FAIL"
        status.detail = f"HTTP {exc.status_code}，错误码 {exc.message}"
        return status
    except ProviderStreamError as exc:
        status.state = "FAIL"
        status.detail = f"流式调用失败，错误码 {exc.code}"
        return status
    except (ProviderBlocked, ValueError) as exc:
        status.state = "FAIL"
        status.detail = str(exc)
        return status
    status.state = "PASS"
    status.detail = f"真实调用成功，返回长度 {len(answer or '')}"
    return status


def _probe_embedding() -> ProviderStatus:
    status = embedding_status()
    if provider_is_local(status.provider) or not status.configured:
        return status
    try:
        vectors = embed_texts(_EMBEDDING_PROBE)
    except ProviderBlocked as exc:
        status.state = "FAIL"
        status.detail = str(exc)
        return status
    except ProviderHTTPError as exc:
        status.state = "FAIL"
        status.detail = f"HTTP {exc.status_code}，错误码 {exc.message}"
        return status
    if not vectors or len(vectors[0]) != settings.embedding_dimension:
        status.state = "FAIL"
        status.detail = "返回向量维度与配置不一致"
        return status
    status.state = "PASS"
    status.detail = f"真实调用成功，维度 {len(vectors[0])}"
    return status


def _probe_rerank() -> ProviderStatus:
    status = rerank_status()
    if status.provider == "lexical" or not status.configured:
        return status
    try:
        rerank(_RERANK_PROBE_QUERY, _RERANK_PROBE_DOCS, top_n=len(_RERANK_PROBE_DOCS))
    except ProviderBlocked as exc:
        status.state = "FAIL"
        status.detail = str(exc)
        return status
    except ProviderHTTPError as exc:
        status.state = "FAIL"
        status.detail = f"HTTP {exc.status_code}，错误码 {exc.message}"
        return status
    status.state = "PASS"
    status.detail = "真实调用成功"
    return status


def provider_is_local(provider: str) -> bool:
    return provider in ("local_hash", "lexical", "local")


def probe(provider_type: str) -> ProviderStatus:
    """对指定 Provider 执行一次最小真实连接测试。"""
    if provider_type == "llm":
        return _probe_llm()
    if provider_type == "embedding":
        return _probe_embedding()
    if provider_type == "rerank":
        return _probe_rerank()
    if provider_type == "ocr":
        return ocr_status()
    if provider_type == "judge":
        return judge_status()
    raise ValueError(f"未知 Provider 类型: {provider_type}")


def probe_all() -> list[ProviderStatus]:
    return [_probe_llm(), _probe_embedding(), _probe_rerank(), ocr_status(), judge_status()]


def lexical_probe_rerank() -> list[tuple[int, str]]:
    """暴露本地重排能力，供连接测试在降级场景下验证链路可用。"""
    return lexical_rerank(_RERANK_PROBE_QUERY, _RERANK_PROBE_DOCS)
