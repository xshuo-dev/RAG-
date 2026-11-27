"""Deterministic evidence sufficiency assessment for agent stopping decisions."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.schemas.chat import SourceOut

_TOKEN = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]{2,}")


def tokens(text: str) -> set[str]:
    result: set[str] = set()
    for raw in _TOKEN.findall(text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]{4,}", raw):
            result.update(raw[index : index + 2] for index in range(len(raw) - 1))
        elif len(raw) > 1:
            result.add(raw)
    return result


def overlap_score(query: str, text: str) -> float:
    query_tokens = tokens(query)
    if not query_tokens:
        return 0.0
    return len(query_tokens & tokens(text)) / len(query_tokens)


@dataclass(slots=True)
class EvidenceAssessment:
    sufficient: bool
    coverage: float
    min_overlap: float
    required_coverage: float
    per_subquery: dict[str, float] = field(default_factory=dict)
    covered_subqueries: list[str] = field(default_factory=list)
    uncovered_subqueries: list[str] = field(default_factory=list)
    source_count: int = 0

    def as_dict(self) -> dict:
        return {
            "sufficient": self.sufficient,
            "coverage": round(self.coverage, 4),
            "min_overlap": self.min_overlap,
            "required_coverage": self.required_coverage,
            "per_subquery": {key: round(value, 4) for key, value in self.per_subquery.items()},
            "covered_subqueries": self.covered_subqueries,
            "uncovered_subqueries": self.uncovered_subqueries,
            "source_count": self.source_count,
        }


def assess_evidence(
    subqueries: list[str],
    sources: list[SourceOut],
    *,
    min_overlap: float,
    required_coverage: float,
    min_sources: int,
) -> EvidenceAssessment:
    unique_queries = list(dict.fromkeys(query for query in subqueries if query.strip()))
    per_subquery: dict[str, float] = {}
    covered: list[str] = []
    uncovered: list[str] = []
    for query in unique_queries:
        best = max((overlap_score(query, source.text) for source in sources), default=0.0)
        per_subquery[query] = best
        if best >= min_overlap:
            covered.append(query)
        else:
            uncovered.append(query)
    coverage = len(covered) / len(unique_queries) if unique_queries else 0.0
    sufficient = (
        len(sources) >= max(1, min_sources)
        and coverage >= required_coverage
        and not uncovered
    )
    return EvidenceAssessment(
        sufficient=sufficient,
        coverage=coverage,
        min_overlap=min_overlap,
        required_coverage=required_coverage,
        per_subquery=per_subquery,
        covered_subqueries=covered,
        uncovered_subqueries=uncovered,
        source_count=len(sources),
    )

