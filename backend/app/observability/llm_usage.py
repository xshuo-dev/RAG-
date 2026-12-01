"""统一 LLM Token / 成本口径。

区分三类请求：
- HTTP 请求：由 middleware 记录到 ``http_requests_total``；
- Provider Probe：由 ``provider_probe_total`` 记录，不进入用户生成 Token；
- 模型生成请求：``llm_generation_requests_total``，并单独记录 Token 口径。

Provider 未返回 usage 时标记 ``MISSING``，绝不把空值当成 0 或估算值。
"""
from __future__ import annotations

from app.core.config import settings
from app.observability.metrics import metrics


def record_generation_failure(source: str, code: str = "") -> None:
    metrics.increment(
        "llm_generation_requests_total",
        {"source": source, "result": "failure", "code": code or "unknown"},
    )


def record_generation_blocked(source: str) -> None:
    metrics.increment(
        "llm_generation_requests_total",
        {"source": source, "result": "blocked", "code": "provider_blocked"},
    )


def record_usage(
    *,
    source: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    cached_tokens: int = 0,
    usage_reported: bool = False,
    cost_status: str = "UNKNOWN",
    estimated_cost: float | None = None,
) -> None:
    model_name = model or "unknown"
    metrics.increment(
        "llm_generation_requests_total",
        {"source": source, "result": "success", "code": "none"},
    )
    metrics.increment(
        "llm_usage_total",
        {
            "source": source,
            "model": model_name,
            "status": "REPORTED" if usage_reported else "MISSING",
        },
    )
    if prompt_tokens:
        metrics.increment("llm_prompt_tokens_total", {"model": model_name, "source": source}, prompt_tokens)
    if completion_tokens:
        metrics.increment(
            "llm_completion_tokens_total", {"model": model_name, "source": source}, completion_tokens
        )
    if total_tokens:
        metrics.increment("llm_tokens_total", {"model": model_name}, total_tokens)
    if cached_tokens:
        metrics.increment("llm_cached_tokens_total", {"model": model_name, "source": source}, cached_tokens)
    if cost_status == "KNOWN" and estimated_cost is not None:
        metrics.increment(
            "llm_cost_total",
            {
                "model": model_name,
                "status": "KNOWN",
                "source": source,
                "price_source": settings.llm_price_source or "unset",
                "price_effective_at": settings.llm_price_effective_at or "unset",
            },
            estimated_cost,
        )
    else:
        # 没有单价时不写入 0 成本，避免把 UNKNOWN 误读成免费。
        metrics.increment(
            "llm_cost_unknown_total",
            {"model": model_name, "source": source},
        )


def record_llm_stats(stats, source: str) -> None:
    record_usage(
        source=source,
        model=stats.model,
        prompt_tokens=stats.prompt_tokens,
        completion_tokens=stats.completion_tokens,
        total_tokens=stats.total_tokens,
        cached_tokens=getattr(stats, "cached_tokens", 0),
        usage_reported=getattr(stats, "usage_reported", False),
        cost_status=stats.cost_status,
        estimated_cost=stats.estimated_cost,
    )
