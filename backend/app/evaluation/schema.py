"""Versioned evaluation dataset schema with strict validation."""
from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, Field, field_validator, model_validator


class EvalCase(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="fact", max_length=32)
    evidence_groups: list[list[str]] = Field(default_factory=list)
    reference_answer: str = ""
    should_refuse: bool = False
    tags: list[str] = Field(default_factory=list)

    @field_validator("evidence_groups")
    @classmethod
    def _non_empty_groups(cls, groups: list[list[str]]) -> list[list[str]]:
        cleaned: list[list[str]] = []
        for group in groups:
            terms = [term.strip() for term in group if term.strip()]
            if not terms:
                raise ValueError("evidence group 不能为空")
            cleaned.append(terms)
        return cleaned

    @model_validator(mode="after")
    def _evidence_required_for_answerable(self) -> EvalCase:
        if not self.should_refuse and not self.evidence_groups:
            raise ValueError(f"case {self.id} 缺少 evidence_groups")
        return self


class EvalDataset(BaseModel):
    schema_version: str = "1.0"
    dataset_id: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=32)
    created_at: str
    description: str = ""
    source: str = ""
    cases: list[EvalCase] = Field(min_length=1)

    @field_validator("cases")
    @classmethod
    def _unique_ids(cls, cases: list[EvalCase]) -> list[EvalCase]:
        ids = [case.id for case in cases]
        if len(ids) != len(set(ids)):
            raise ValueError("case id 必须唯一")
        return cases


def load_dataset(path: str | Path) -> EvalDataset:
    raw = Path(path).read_bytes()
    return EvalDataset.model_validate_json(raw)


def dataset_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

