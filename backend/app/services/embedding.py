"""Embedding gateway with explicit real and deterministic local providers."""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

import httpx

from app.core.config import settings
from app.services.provider_errors import ProviderHTTPError, classify_status, error_body


class ProviderBlocked(RuntimeError):
    """A provider cannot run because credentials or external configuration are absent."""

    def __init__(self, provider: str, reason: str):
        super().__init__(f"{provider}: {reason}")
        self.provider = provider
        self.reason = reason


def embedding_profile() -> str:
    provider = settings.embedding_provider.lower()
    if provider == "local_hash":
        return f"local_hash:v1:{settings.embedding_dimension}"
    return f"{provider}:{settings.embedding_model}:{settings.embedding_dimension}:v1"


def _tokens(text: str) -> list[str]:
    lowered = text.lower()
    words = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]", lowered)
    chinese = re.findall(r"[\u4e00-\u9fff]+", lowered)
    for run in chinese:
        words.extend(run[index : index + 2] for index in range(max(0, len(run) - 1)))
    return words


def _hash_embedding(text: str) -> list[float]:
    """Deterministic lexical hash embedding. This is simulation, not a semantic model."""
    counts = Counter(_tokens(text))
    if not counts:
        raise ValueError("无法对空文本生成向量")
    vector = [0.0] * settings.embedding_dimension
    for token, count in counts.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
        index = int.from_bytes(digest[:8], "little") % settings.embedding_dimension
        sign = 1.0 if digest[8] & 1 else -1.0
        vector[index] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        raise ValueError("向量规范化失败")
    return [round(value / norm, 8) for value in vector]


def _dashscope_embedding(texts: list[str]) -> list[list[float]]:
    if not settings.dashscope_api_key:
        raise ProviderBlocked("dashscope_embedding", "DASHSCOPE_API_KEY 未配置")
    # Embedding 固定使用 DashScope 兼容端点，不随 LLM_PROVIDER 切换而改变，
    # 避免切到 DeepSeek 后把 DashScope Key 发往错误端点。
    base_url = (settings.dashscope_llm_base_url or "").strip()
    if not base_url:
        raise ProviderBlocked("dashscope_embedding", "DASHSCOPE_LLM_BASE_URL 未配置")
    url = f"{base_url.rstrip('/')}/embeddings"
    headers = {"Authorization": f"Bearer {settings.dashscope_api_key}"}
    vectors: list[list[float]] = []
    batch_size = max(1, settings.embedding_batch_size)
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        body = {
            "model": settings.embedding_model,
            "input": batch,
            "dimension": settings.embedding_dimension,
        }
        response = httpx.post(
            url,
            json=body,
            headers=headers,
            timeout=settings.embedding_timeout_seconds,
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ProviderHTTPError(
                exc.response.status_code, classify_status(exc.response.status_code, error_body(exc.response))
            ) from exc
        data = response.json()["data"]
        if len(data) != len(batch):
            raise RuntimeError("Embedding provider returned a mismatched batch size")
        vectors.extend(item["embedding"] for item in data)
    return vectors


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return vectors one-to-one with input texts using the configured provider."""
    if not texts:
        return []
    provider = settings.embedding_provider.lower()
    if provider == "local_hash":
        return [_hash_embedding(text) for text in texts]
    if provider == "dashscope":
        return _dashscope_embedding(texts)
    raise ProviderBlocked("embedding", f"未知的 EMBEDDING_PROVIDER={provider}")


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
