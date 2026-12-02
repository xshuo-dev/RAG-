"""LLM 流式生成：调用阿里云百炼 qwen-plus（OpenAI 兼容 /chat/completions）。

包含：
- 对瞬时故障（超时/网络中断/429/5xx）的有限次重试，鉴权类错误不重试。
- Token 用量与延迟统计（LLMCallStats），供观测与计费使用。
- 流式开始产出后不重试，避免重复输出。
"""
from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx

from app.core.config import settings
from app.services.embedding import ProviderBlocked
from app.services.provider_errors import (
    ProviderHTTPError,
    ProviderStreamError,
    classify_status,
    error_body,
)

# 允许重试的瞬时错误码：超时、网络中断、限流、服务不可用。
_RETRYABLE_CODES = {
    "provider_timeout",
    "provider_network",
    "provider_rate_limited",
    "provider_unavailable",
}


@dataclass
class LLMCallStats:
    """单次 LLM 调用的可观测统计，全部来自真实响应，不做估算。"""

    provider: str = ""
    model: str = ""
    attempts: int = 0
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    usage_reported: bool = False
    degraded: bool = False
    last_error_code: str = ""
    finished: bool = False
    # 成本估算：仅在配置了单价时计算；无价格数据保持 UNKNOWN，绝不虚构金额
    estimated_cost: float | None = None
    cost_status: str = "UNKNOWN"

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "attempts": self.attempts,
            "latency_ms": round(self.latency_ms, 3),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cached_tokens": self.cached_tokens,
            "total_tokens": self.total_tokens,
            "usage_reported": self.usage_reported,
            "degraded": self.degraded,
            "last_error_code": self.last_error_code,
            "finished": self.finished,
            "estimated_cost": self.estimated_cost,
            "cost_status": self.cost_status,
        }


def _parse_price(value: str) -> float | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        price = float(text)
    except ValueError:
        return None
    return price if price >= 0 else None


def estimate_cost(stats: LLMCallStats) -> tuple[float | None, str]:
    """按配置单价估算成本；任一单价缺失即返回 (None, UNKNOWN)。"""
    input_price = _parse_price(settings.llm_price_input_per_1k)
    output_price = _parse_price(settings.llm_price_output_per_1k)
    if input_price is None or output_price is None:
        return None, "UNKNOWN"
    cost = stats.prompt_tokens / 1000.0 * input_price + stats.completion_tokens / 1000.0 * output_price
    return round(cost, 6), "KNOWN"


@dataclass(frozen=True)
class LLMProviderConfig:
    """单个 LLM Provider 的完整调用配置，凭据与端点严格隔离。"""

    name: str
    api_key: str
    base_url: str
    model: str
    extra_body: dict = field(default_factory=dict)


# DeepSeek 不接受 DashScope 模型名；命中这些前缀时直接拒绝，避免错误请求。
_DASHSCOPE_MODEL_PREFIXES = ("qwen", "text-embedding", "gte-", "qwen-vl", "qwen3")


def _normalize_base_url(url: str) -> str:
    return (url or "").strip().rstrip("/")


def resolve_dashscope_provider(
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> LLMProviderConfig:
    """DashScope OpenAI 兼容配置，供 LLM/Embedding/OCR/Judge 独立复用。

    ``model_override`` 允许 Judge 使用独立的 JUDGE_MODEL，而不受 LLM_MODEL 影响；
    ``base_url_override`` 允许固定走 DashScope 端点，避免被 LLM_BASE_URL 误导。
    """
    api_key = settings.dashscope_api_key.strip()
    if not api_key:
        raise ProviderBlocked("dashscope_llm", "DASHSCOPE_API_KEY 未配置")
    base_url = _normalize_base_url(
        base_url_override or settings.llm_base_url or settings.dashscope_llm_base_url
    )
    if not base_url:
        raise ProviderBlocked("dashscope_llm", "LLM_BASE_URL 未配置")
    model = (model_override or settings.llm_model).strip()
    if not model:
        raise ProviderBlocked("dashscope_llm", "LLM_MODEL 未配置")
    return LLMProviderConfig(
        name="dashscope",
        api_key=api_key,
        base_url=base_url,
        model=model,
        # qwen 系列默认开启思考模式，问答场景需显式关闭
        extra_body={"enable_thinking": False},
    )


def resolve_llm_provider() -> LLMProviderConfig:
    """按 LLM_PROVIDER 解析调用配置；绝不跨 Provider 复用凭据。"""
    provider = settings.llm_provider.strip().lower()
    if provider == "dashscope":
        return resolve_dashscope_provider()
    if provider == "deepseek":
        api_key = settings.deepseek_api_key.strip()
        if not api_key:
            raise ProviderBlocked("deepseek_llm", "DEEPSEEK_API_KEY 未配置")
        base_url = _normalize_base_url(settings.deepseek_base_url or "https://api.deepseek.com")
        if not base_url:
            raise ProviderBlocked("deepseek_llm", "DEEPSEEK_BASE_URL 未配置")
        model = settings.deepseek_model.strip()
        if not model:
            raise ProviderBlocked("deepseek_llm", "DEEPSEEK_MODEL 未配置")
        if model.lower().startswith(_DASHSCOPE_MODEL_PREFIXES):
            raise ProviderBlocked(
                "deepseek_llm",
                f"DEEPSEEK_MODEL 不能使用 DashScope 模型名: {model}",
            )
        return LLMProviderConfig(
            name="deepseek",
            api_key=api_key,
            base_url=base_url,
            model=model,
        )
    raise ProviderBlocked("llm", f"未知的 LLM_PROVIDER={provider}")


def active_llm_provider() -> str:
    """当前生效的 LLM Provider 名称（小写）。"""
    return settings.llm_provider.strip().lower()


def active_llm_model() -> str:
    """当前生效的 LLM 模型；DeepSeek 使用独立模型配置。"""
    if active_llm_provider() == "deepseek":
        return settings.deepseek_model
    return settings.llm_model


def llm_credential_configured() -> bool:
    """当前 Provider 的凭据是否已配置；绝不跨 Provider 判定。"""
    provider = active_llm_provider()
    if provider == "deepseek":
        return bool(settings.deepseek_api_key.strip())
    if provider == "dashscope":
        return bool(settings.dashscope_api_key.strip())
    return False


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.message in _RETRYABLE_CODES
    if isinstance(exc, ProviderStreamError):
        return exc.code in _RETRYABLE_CODES
    return False


def _attempt_once(
    provider: LLMProviderConfig,
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    stats: LLMCallStats,
) -> Iterator[str]:
    """执行一次流式请求；解析 usage 统计，逐段产出增量。"""
    url = f"{provider.base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {provider.api_key}"}
    body = {
        "model": provider.model,
        "messages": messages,
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if provider.extra_body:
        body.update(provider.extra_body)
    if provider.name == "deepseek":
        # DeepSeek 默认不在流式响应中返回 usage，需显式开启，否则 Token 统计恒为 0。
        body["stream_options"] = {"include_usage": True}
    stats.provider = provider.name
    stats.model = provider.model
    with httpx.stream("POST", url, json=body, headers=headers, timeout=settings.llm_timeout_seconds) as resp:
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            code = classify_status(exc.response.status_code, error_body(exc.response))
            raise ProviderHTTPError(exc.response.status_code, code) from exc
        for line in resp.iter_lines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                obj = json.loads(payload)
            except json.JSONDecodeError:
                continue
            usage = obj.get("usage")
            if isinstance(usage, dict):
                stats.usage_reported = True
                stats.prompt_tokens = int(usage.get("prompt_tokens", stats.prompt_tokens) or 0)
                stats.completion_tokens = int(usage.get("completion_tokens", stats.completion_tokens) or 0)
                stats.total_tokens = int(usage.get("total_tokens", stats.total_tokens) or 0)
                details = usage.get("prompt_tokens_details")
                cached = details.get("cached_tokens") if isinstance(details, dict) else None
                if cached is None:
                    # DeepSeek 使用 prompt_cache_hit_tokens 表示命中缓存的输入 Token。
                    cached = usage.get("prompt_cache_hit_tokens")
                if cached is not None:
                    stats.cached_tokens = int(cached or 0)
            choices = obj.get("choices") or []
            if not choices:
                # DeepSeek 在 stream_options.include_usage=true 时会追加
                # choices=[] 的纯 usage 尾块，必须跳过而不是判定为格式错误。
                if isinstance(usage, dict):
                    continue
                raise ProviderStreamError("模型响应格式异常，流式解析失败。", "provider_invalid_response")
            try:
                delta = choices[0].get("delta", {}).get("content")
            except (KeyError, IndexError, TypeError) as exc:
                raise ProviderStreamError("模型响应格式异常，流式解析失败。", "provider_invalid_response") from exc
            if delta:
                stats.finished = True
                yield delta


def _stream_with_provider(
    provider: LLMProviderConfig,
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1024,
    stats: LLMCallStats | None = None,
) -> Iterator[str]:
    """按已解析的 Provider 配置流式生成；对瞬时故障做有限次重试并记录统计。"""
    stats = stats if stats is not None else LLMCallStats()
    max_attempts = max(1, settings.llm_max_attempts)
    started = time.perf_counter()
    yielded_any = False
    for attempt in range(1, max_attempts + 1):
        stats.attempts = attempt
        yielded_this_attempt = False

        def _gen() -> Iterator[str]:
            nonlocal yielded_this_attempt
            for delta in _attempt_once(provider, messages, temperature, max_tokens, stats):
                yielded_this_attempt = True
                yield delta

        try:
            yield from _gen()
            yielded_any = yielded_any or yielded_this_attempt
            stats.latency_ms = (time.perf_counter() - started) * 1000.0
            stats.degraded = stats.attempts > 1
            stats.estimated_cost, stats.cost_status = estimate_cost(stats)
            return
        except (ProviderHTTPError, ProviderStreamError) as exc:
            stats.last_error_code = getattr(exc, "message", None) or getattr(exc, "code", "")
            # 只要本次尝试已经向前端产出过增量，就不能重试：否则开头会被重复发送。
            if (
                not _is_retryable(exc)
                or yielded_any
                or yielded_this_attempt
                or attempt == max_attempts
            ):
                stats.latency_ms = (time.perf_counter() - started) * 1000.0
                raise
            time.sleep(settings.llm_retry_backoff_seconds * attempt)
        except httpx.HTTPError as exc:
            code = "provider_timeout" if isinstance(exc, httpx.TimeoutException) else "provider_network"
            stats.last_error_code = code
            stats.latency_ms = (time.perf_counter() - started) * 1000.0
            if yielded_this_attempt or attempt == max_attempts:
                message = (
                    "模型服务请求超时，请稍后重试。"
                    if code == "provider_timeout"
                    else "模型服务连接中断，请检查网络后重试。"
                )
                raise ProviderStreamError(message, code) from exc
            time.sleep(settings.llm_retry_backoff_seconds * attempt)


def stream_chat(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1024,
    stats: LLMCallStats | None = None,
) -> Iterator[str]:
    """按 LLM_PROVIDER 流式对话（DashScope 或 DeepSeek）。"""
    provider = resolve_llm_provider()
    return _stream_with_provider(
        provider,
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stats=stats,
    )


def build_messages(system: str, history: list[dict], question: str) -> list[dict]:
    """组装 messages：system + 历史多轮 + 当前问题。"""
    messages = [{"role": "system", "content": system}]
    for turn in history[-6:]:  # 仅保留最近 6 条历史，控制上下文
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})
    return messages


def complete_chat(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1024,
    stats: LLMCallStats | None = None,
) -> str:
    """Collect the streaming response into a complete answer for non-SSE callers."""
    return "".join(stream_chat(messages, temperature=temperature, max_tokens=max_tokens, stats=stats))


def complete_dashscope_chat(
    messages: list[dict],
    temperature: float = 0.0,
    max_tokens: int = 1024,
    stats: LLMCallStats | None = None,
    model: str | None = None,
) -> str:
    """固定使用 DashScope 的补全调用，供 Judge/OCR 使用，不受 LLM_PROVIDER 影响。"""
    provider = resolve_dashscope_provider(
        model_override=model,
        base_url_override=settings.dashscope_llm_base_url,
    )
    return "".join(
        _stream_with_provider(
            provider,
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stats=stats,
        )
    )
