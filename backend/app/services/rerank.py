"""Rerank gateway: real provider, deterministic lexical fallback, circuit breaker.

熔断语义：
- 连续失败达到阈值后开启熔断，冷却期内直接走 lexical，不再请求外部服务。
- 冷却期结束后进入半开状态，允许一次探测；成功则关闭，失败则重新计时。
- 连接测试 / 手动恢复使用 ``force=True`` 强制探测。

``rerank()`` 保留旧的“失败即抛出”语义，供历史调用方使用；
检索主链路使用 ``rerank_with_status()``，它不会抛出 Provider 异常，
而是返回真实降级状态，便于 Trace 如实记录。
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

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


@dataclass
class RerankOutcome:
    """一次重排的真实结果与状态，供检索 Trace 如实记录。"""

    status: str
    ranked: list[tuple[int, str]] = field(default_factory=list)
    provider: str = ""
    error_code: str = ""
    response_status: int | None = None
    degraded: bool = False
    circuit_open: bool = False

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "provider": self.provider,
            "error_code": self.error_code,
            "response_status": self.response_status,
            "degraded": self.degraded,
            "circuit_open": self.circuit_open,
            "selected": len(self.ranked),
        }


@dataclass
class _Circuit:
    failures: int = 0
    opened_at: float = 0.0
    error_code: str = ""


_circuit_lock = threading.Lock()
_circuit = _Circuit()


def _cooldown_seconds() -> float:
    return max(0.0, float(settings.rerank_circuit_cooldown_seconds))


def _failure_threshold() -> int:
    return max(1, int(settings.rerank_circuit_failure_threshold))


def _circuit_state_locked(now: float) -> tuple[str, float]:
    """返回 (state, remaining_seconds)；state 为 closed / open / half_open。"""
    if _circuit.opened_at <= 0:
        return "closed", 0.0
    remaining = _cooldown_seconds() - (now - _circuit.opened_at)
    if remaining > 0:
        return "open", remaining
    return "half_open", 0.0


def rerank_circuit_status() -> dict:
    """只读熔断状态，不发起任何外部请求。"""
    now = time.monotonic()
    with _circuit_lock:
        state, remaining = _circuit_state_locked(now)
        opened_at_text = ""
        if _circuit.opened_at > 0:
            opened_wall = time.time() - (now - _circuit.opened_at)
            opened_at_text = datetime.fromtimestamp(opened_wall).strftime("%Y-%m-%d %H:%M:%S")
        return {
            "state": state,
            "failures": _circuit.failures,
            "failure_threshold": _failure_threshold(),
            "cooldown_seconds": _cooldown_seconds(),
            "remaining_seconds": round(max(0.0, remaining), 3),
            "opened_at_text": opened_at_text,
            "error_code": _circuit.error_code,
            "degraded": state != "closed",
        }


def rerank_reset() -> dict:
    """手动关闭熔断并清零失败计数，下一次调用会重新真实探测。"""
    with _circuit_lock:
        _circuit.failures = 0
        _circuit.opened_at = 0.0
        _circuit.error_code = ""
    return rerank_circuit_status()


def _record_failure(code: str) -> None:
    with _circuit_lock:
        _circuit.failures += 1
        _circuit.error_code = code
        if _circuit.failures >= _failure_threshold():
            _circuit.opened_at = time.monotonic()


def _record_success() -> None:
    with _circuit_lock:
        _circuit.failures = 0
        _circuit.opened_at = 0.0
        _circuit.error_code = ""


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


def _fallback_outcome(
    query: str,
    documents: list[str],
    top_n: int,
    *,
    status: str,
    error_code: str,
    circuit_open: bool = False,
    response_status: int | None = None,
) -> RerankOutcome:
    return RerankOutcome(
        status=status,
        ranked=lexical_rerank(query, documents)[:top_n],
        provider="lexical",
        error_code=error_code,
        response_status=response_status,
        degraded=True,
        circuit_open=circuit_open,
    )


def rerank_with_status(
    query: str,
    documents: list[str],
    top_n: int = 4,
    *,
    force: bool = False,
) -> RerankOutcome:
    """执行重排并返回真实状态；外部失败时确定性降级为 lexical，绝不伪造成功。"""
    if not documents:
        return RerankOutcome(status="none", provider=settings.rerank_provider.lower())

    provider = settings.rerank_provider.lower()
    if provider == "dashscope":
        circuit = rerank_circuit_status()
        if circuit["state"] == "open" and not force:
            return _fallback_outcome(
                query,
                documents,
                top_n,
                status="fallback_lexical_circuit_open",
                error_code=circuit["error_code"] or "provider_unavailable",
                circuit_open=True,
            )
        if not settings.dashscope_api_key or not settings.dashscope_base_url:
            return _fallback_outcome(
                query,
                documents,
                top_n,
                status="fallback_lexical_provider_blocked",
                error_code="provider_blocked",
            )
        try:
            ranked = _dashscope_rerank(query, documents, top_n)[:top_n]
        except ProviderHTTPError as exc:
            _record_failure(exc.message)
            return _fallback_outcome(
                query,
                documents,
                top_n,
                status="fallback_lexical",
                error_code=exc.message,
                response_status=exc.status_code,
            )
        except httpx.TimeoutException:
            _record_failure("provider_timeout")
            return _fallback_outcome(
                query, documents, top_n, status="fallback_lexical", error_code="provider_timeout"
            )
        except httpx.HTTPError:
            _record_failure("provider_network")
            return _fallback_outcome(
                query, documents, top_n, status="fallback_lexical", error_code="provider_network"
            )
        except ProviderBlocked:
            return _fallback_outcome(
                query, documents, top_n, status="fallback_lexical_provider_blocked", error_code="provider_blocked"
            )
        except (KeyError, IndexError, TypeError, ValueError):
            _record_failure("provider_invalid_response")
            return _fallback_outcome(
                query, documents, top_n, status="fallback_lexical", error_code="provider_invalid_response"
            )
        _record_success()
        return RerankOutcome(status="dashscope", ranked=ranked, provider="dashscope")

    if provider == "lexical":
        return RerankOutcome(
            status="lexical_configured",
            ranked=lexical_rerank(query, documents)[:top_n],
            provider="lexical",
            degraded=True,
        )
    if provider == "none":
        return RerankOutcome(
            status="disabled",
            ranked=[(index, document) for index, document in enumerate(documents[:top_n])],
            provider="none",
        )
    raise ProviderBlocked("rerank", f"未知的 RERANK_PROVIDER={provider}")


def rerank(query: str, documents: list[str], top_n: int = 4) -> list[tuple[int, str]]:
    """Legacy entry point: raises on provider failure instead of degrading."""
    if not documents:
        return []
    provider = settings.rerank_provider.lower()
    if provider == "dashscope":
        try:
            ranked = _dashscope_rerank(query, documents, top_n)[:top_n]
        except ProviderHTTPError as exc:
            _record_failure(exc.message)
            raise
        except httpx.HTTPError as exc:
            _record_failure("provider_timeout" if isinstance(exc, httpx.TimeoutException) else "provider_network")
            raise
        _record_success()
        return ranked
    if provider == "lexical":
        return lexical_rerank(query, documents)[:top_n]
    if provider == "none":
        return [(index, document) for index, document in enumerate(documents[:top_n])]
    raise ProviderBlocked("rerank", f"未知的 RERANK_PROVIDER={provider}")
