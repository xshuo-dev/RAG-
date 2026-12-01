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
from dataclasses import dataclass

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
    total_tokens: int = 0
    degraded: bool = False
    last_error_code: str = ""
    finished: bool = False

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "attempts": self.attempts,
            "latency_ms": round(self.latency_ms, 3),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "degraded": self.degraded,
            "last_error_code": self.last_error_code,
            "finished": self.finished,
        }


def _ensure_provider() -> None:
    provider = settings.llm_provider.lower()
    if provider != "dashscope":
        raise ProviderBlocked("llm", f"未知的 LLM_PROVIDER={provider}")
    if not settings.dashscope_api_key:
        raise ProviderBlocked("dashscope_llm", "DASHSCOPE_API_KEY 未配置")
    if not settings.llm_base_url:
        raise ProviderBlocked("dashscope_llm", "LLM_BASE_URL 未配置")


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.message in _RETRYABLE_CODES
    if isinstance(exc, ProviderStreamError):
        return exc.code in _RETRYABLE_CODES
    return False


def _attempt_once(
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    stats: LLMCallStats,
) -> Iterator[str]:
    """执行一次流式请求；解析 usage 统计，逐段产出增量。"""
    url = f"{settings.llm_base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.dashscope_api_key}"}
    body = {
        "model": settings.llm_model,
        "messages": messages,
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
        # qwen 系列默认开启思考模式，问答场景需显式关闭，否则会输出 reasoning
        "enable_thinking": False,
    }
    stats.provider = settings.llm_provider
    stats.model = settings.llm_model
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
                stats.prompt_tokens = int(usage.get("prompt_tokens", stats.prompt_tokens) or 0)
                stats.completion_tokens = int(usage.get("completion_tokens", stats.completion_tokens) or 0)
                stats.total_tokens = int(usage.get("total_tokens", stats.total_tokens) or 0)
            try:
                delta = obj["choices"][0].get("delta", {}).get("content")
            except (KeyError, IndexError, TypeError) as exc:
                raise ProviderStreamError("模型响应格式异常，流式解析失败。", "provider_invalid_response") from exc
            if delta:
                stats.finished = True
                yield delta


def stream_chat(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1024,
    stats: LLMCallStats | None = None,
) -> Iterator[str]:
    """流式对话，逐段 yield 文本增量；对瞬时故障做有限次重试并记录统计。"""
    _ensure_provider()
    stats = stats if stats is not None else LLMCallStats()
    max_attempts = max(1, settings.llm_max_attempts)
    started = time.perf_counter()
    yielded_any = False
    for attempt in range(1, max_attempts + 1):
        stats.attempts = attempt
        yielded_this_attempt = False

        def _gen() -> Iterator[str]:
            nonlocal yielded_this_attempt
            for delta in _attempt_once(messages, temperature, max_tokens, stats):
                yielded_this_attempt = True
                yield delta

        try:
            yield from _gen()
            yielded_any = yielded_any or yielded_this_attempt
            stats.latency_ms = (time.perf_counter() - started) * 1000.0
            stats.degraded = stats.attempts > 1
            return
        except (ProviderHTTPError, ProviderStreamError) as exc:
            stats.last_error_code = getattr(exc, "message", None) or getattr(exc, "code", "")
            if not _is_retryable(exc) or yielded_any or attempt == max_attempts:
                stats.latency_ms = (time.perf_counter() - started) * 1000.0
                raise
            time.sleep(settings.llm_retry_backoff_seconds * attempt)
        except httpx.HTTPError as exc:
            code = "provider_timeout" if isinstance(exc, httpx.TimeoutException) else "provider_network"
            stats.last_error_code = code
            stats.latency_ms = (time.perf_counter() - started) * 1000.0
            if attempt == max_attempts:
                message = (
                    "模型服务请求超时，请稍后重试。"
                    if code == "provider_timeout"
                    else "模型服务连接中断，请检查网络后重试。"
                )
                raise ProviderStreamError(message, code) from exc
            time.sleep(settings.llm_retry_backoff_seconds * attempt)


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
