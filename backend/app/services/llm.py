"""LLM 流式生成：调用阿里云百炼 qwen-plus（OpenAI 兼容 /chat/completions）。"""
import json
from collections.abc import Iterator

import httpx

from app.core.config import settings
from app.services.embedding import ProviderBlocked
from app.services.provider_errors import (
    ProviderHTTPError,
    ProviderStreamError,
    classify_status,
    error_body,
)


def _ensure_provider() -> None:
    provider = settings.llm_provider.lower()
    if provider != "dashscope":
        raise ProviderBlocked("llm", f"未知的 LLM_PROVIDER={provider}")
    if not settings.dashscope_api_key:
        raise ProviderBlocked("dashscope_llm", "DASHSCOPE_API_KEY 未配置")
    if not settings.llm_base_url:
        raise ProviderBlocked("dashscope_llm", "LLM_BASE_URL 未配置")


def stream_chat(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1024,
) -> Iterator[str]:
    """流式对话，逐段 yield 文本增量。"""
    _ensure_provider()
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
    try:
        with httpx.stream("POST", url, json=body, headers=headers, timeout=120) as resp:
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
                try:
                    delta = obj["choices"][0].get("delta", {}).get("content")
                except (KeyError, IndexError, TypeError) as exc:
                    raise ProviderStreamError("模型响应格式异常，流式解析失败。", "provider_invalid_response") from exc
                if delta:
                    yield delta
    except httpx.HTTPError as exc:
        # 连接超时、连接重置等传输层故障：明确归为流式中断，不伪装为成功。
        if isinstance(exc, httpx.TimeoutException):
            raise ProviderStreamError("模型服务请求超时，请稍后重试。", "provider_timeout") from exc
        raise ProviderStreamError("模型服务连接中断，请检查网络后重试。", "provider_network") from exc


def build_messages(system: str, history: list[dict], question: str) -> list[dict]:
    """组装 messages：system + 历史多轮 + 当前问题。"""
    messages = [{"role": "system", "content": system}]
    for turn in history[-6:]:  # 仅保留最近 6 条历史，控制上下文
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})
    return messages


def complete_chat(messages: list[dict], temperature: float = 0.3, max_tokens: int = 1024) -> str:
    """Collect the streaming response into a complete answer for non-SSE callers."""
    return "".join(stream_chat(messages, temperature=temperature, max_tokens=max_tokens))
