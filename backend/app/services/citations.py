"""Citation marker validation against the retrieved source list."""
from __future__ import annotations

import re
from dataclasses import dataclass

CITATION_PATTERN = re.compile(r"\[(\d+)\]")


@dataclass(slots=True)
class CitationValidation:
    valid: bool
    cited: list[int]
    invalid: list[int]
    uncited_sources: list[int]
    citation_count: int

    def as_dict(self) -> dict:
        return {
            "valid": self.valid,
            "cited": self.cited,
            "invalid": self.invalid,
            "uncited_sources": self.uncited_sources,
            "citation_count": self.citation_count,
        }


def validate_citations(answer: str, source_count: int) -> CitationValidation:
    markers = [int(value) for value in CITATION_PATTERN.findall(answer)]
    unique = sorted(set(markers))
    invalid = [marker for marker in unique if marker < 1 or marker > source_count]
    cited = [marker for marker in unique if 1 <= marker <= source_count]
    uncited = [index for index in range(1, source_count + 1) if index not in cited]
    return CitationValidation(
        valid=bool(cited) and not invalid,
        cited=cited,
        invalid=invalid,
        uncited_sources=uncited,
        citation_count=len(markers),
    )
