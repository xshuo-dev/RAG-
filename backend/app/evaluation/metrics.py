"""Deterministic retrieval and citation metrics for RAG evaluation."""
from __future__ import annotations

import math
import re

from app.services.citations import validate_citations

_WHITESPACE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    return _WHITESPACE.sub("", text).casefold()


def matches_group(text: str, group: list[str]) -> bool:
    normalized = _normalize(text)
    return any(_normalize(term) in normalized for term in group)


def matches_all_groups(text: str, groups: list[list[str]]) -> bool:
    return bool(groups) and all(matches_group(text, group) for group in groups)


def covered_groups(texts: list[str], groups: list[list[str]]) -> int:
    return sum(
        1
        for group in groups
        if any(matches_group(text, group) for text in texts)
    )


def context_recall(texts: list[str], groups: list[list[str]]) -> float:
    if not groups:
        return 1.0
    return covered_groups(texts, groups) / len(groups)


def hit_rate_at_k(relevance: list[list[int]], k: int) -> float:
    if not relevance:
        return 0.0
    return sum(1 for ranks in relevance if any(ranks[:k])) / len(relevance)


def mrr_at_k(relevance: list[list[int]], k: int) -> float:
    if not relevance:
        return 0.0
    total = 0.0
    for ranks in relevance:
        rank = next((index for index, value in enumerate(ranks[:k]) if value), None)
        if rank is not None:
            total += 1.0 / (rank + 1)
    return total / len(relevance)


def ndcg_at_k(relevance: list[list[int]], k: int) -> float:
    if not relevance:
        return 0.0
    scores: list[float] = []
    for ranks in relevance:
        dcg = sum(
            value / math.log2(index + 2)
            for index, value in enumerate(ranks[:k])
        )
        ideal = sorted(ranks, reverse=True)[:k]
        idcg = sum(
            value / math.log2(index + 2)
            for index, value in enumerate(ideal)
        )
        scores.append(dcg / idcg if idcg > 0 else 0.0)
    return sum(scores) / len(scores)


def context_precision(relevance: list[list[int]], k: int) -> float:
    """Relevant returned chunks / actually returned chunks (truncated to k)."""
    ratios: list[float] = []
    for ranks in relevance:
        truncated = ranks[:k]
        ratios.append(sum(truncated) / len(truncated) if truncated else 0.0)
    return sum(ratios) / len(ratios) if ratios else 0.0


def citation_metrics(
    answer: str,
    sources: list,
    evidence_groups: list[list[str]],
) -> dict:
    """Citation validity plus proxy precision/recall against labeled evidence."""
    validation = validate_citations(answer, len(sources))
    cited_sources = [
        sources[index - 1]
        for index in validation.cited
        if 0 <= index - 1 < len(sources)
    ]
    cited_texts = [getattr(source, "text", "") for source in cited_sources]
    supported = sum(1 for text in cited_texts if matches_all_groups(text, evidence_groups))
    precision = supported / len(cited_texts) if cited_texts else 0.0
    recall = (
        covered_groups(cited_texts, evidence_groups) / len(evidence_groups)
        if evidence_groups
        else 1.0
    )
    return {
        **validation.as_dict(),
        "citation_precision": round(precision, 4),
        "citation_recall": round(recall, 4),
    }


def aggregate(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0

