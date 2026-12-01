"""Rerank gateway with a real provider and an explicit deterministic fallback."""
from __future__ import annotations

import re

import httpx

from app.core.config import settings
from app.services.embedding import ProviderBlocked
from app.services.provider_errors import ProviderHTTPError, classify_status, error_body

TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]{2,}")


def _tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in TOKEN_PATTERN.findall(text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]{2,}", raw):
            tokens.add(raw)
            tokens.update(raw[index : index + 2] for index in range(len(raw) - 1))
        elif len(raw) > 1:
            tokens.add(raw)
    return tokens


def lexical_rerank(query: str, documents: list[str]) -> list[tuple[int, str]]:
    """Deterministic lexical relevance. This is a fallback, not a learned reranker."""
    query_tokens = _tokens(query)
    normalized_query = re.sub(r"\s+", "", query).lower()
    scored: list[tuple[float, int, str]] = []
    for index, document in enumerate(documents):
        document_tokens = _tokens(document)
        overlap = len(query_tokens & document_tokens) / max(1, len(query_tokens))
        phrase_bonus = 0.35 if normalized_query and normalized_query in re.sub(r"\s+", "", document).lower() else 0.0
        density = len(query_tokens & document_tokens) / max(1, len(document_tokens))
        score = overlap * 0.7 + min(density, 0.3) * 0.2 + phrase_bonus
        scored.append((score, index, document))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [(index, document) for _, index, document in scored]


def _dashscope_rerank(query: str, documents: list[str], top_n: int) -> list[tuple[int, str]]:
    if not settings.dashscope_api_key:
        raise ProviderBlocked("dashscope_rerank", "DASHSCOPE_API_KEY 未配置")
    if not settings.dashscope_base_url:
        raise ProviderBlocked("dashscope_rerank", "DASHSCOPE_BASE_URL 未配置")
    url = f"{settings.dashscope_base_url.rstrip('/')}/services/rerank/text-rerank/text-rerank"
    headers = {"Authorization": f"Bearer {settings.dashscope_api_key}"}
    body = {
        "model": settings.rerank_model,
        "input": {"query": query, "documents": documents},
        "parameters": {"return_documents": False, "top_n": min(top_n, len(documents))},
    }
    response = httpx.post(
        url,
        json=body,
        headers=headers,
        timeout=settings.rerank_timeout_seconds,
    )
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ProviderHTTPError(
            exc.response.status_code, classify_status(exc.response.status_code, error_body(exc.response))
        ) from exc
    results = response.json()["output"]["results"]
    return [
        (int(result["index"]), documents[int(result["index"])])
        for result in results
        if 0 <= int(result["index"]) < len(documents)
    ]


def rerank(query: str, documents: list[str], top_n: int = 4) -> list[tuple[int, str]]:
    """Rerank using DASHSCOPE, lexical fallback, or identity when explicitly disabled."""
    if not documents:
        return []
    provider = settings.rerank_provider.lower()
    if provider == "dashscope":
        return _dashscope_rerank(query, documents, top_n)[:top_n]
    if provider == "lexical":
        return lexical_rerank(query, documents)[:top_n]
    if provider == "none":
        return [(index, document) for index, document in enumerate(documents[:top_n])]
    raise ProviderBlocked("rerank", f"未知的 RERANK_PROVIDER={provider}")
