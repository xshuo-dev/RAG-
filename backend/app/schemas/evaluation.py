"""R4 评估接口 Pydantic 模型。"""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


def _fmt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def _load(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


class EvalCaseIn(BaseModel):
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
    def _evidence_required(self) -> EvalCaseIn:
        if not self.should_refuse and not self.evidence_groups:
            raise ValueError(f"样本 {self.id} 缺少 evidence_groups")
        return self


class SampleIn(EvalCaseIn):
    pass


class SampleImportIn(BaseModel):
    cases: list[SampleIn] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _unique_ids(self) -> SampleImportIn:
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("case id 必须唯一")
        return self


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class DatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None


class SampleOut(BaseModel):
    id: int
    dataset_id: int
    case_id: str
    question: str
    category: str
    evidence_groups: list[list[str]]
    reference_answer: str
    should_refuse: bool
    tags: list[str]
    sort_order: int
    created_at: str

    @classmethod
    def from_sample(cls, s) -> SampleOut:
        return cls(
            id=s.id,
            dataset_id=s.dataset_id,
            case_id=s.case_id,
            question=s.question,
            category=s.category,
            evidence_groups=_load(s.evidence_groups_json, []),
            reference_answer=s.reference_answer or "",
            should_refuse=s.should_refuse,
            tags=_load(s.tags_json, []),
            sort_order=s.sort_order,
            created_at=_fmt(s.created_at),
        )


class DatasetOut(BaseModel):
    id: int
    name: str
    description: str
    case_count: int
    created_at: str
    updated_at: str

    @classmethod
    def from_dataset(cls, d) -> DatasetOut:
        return cls(
            id=d.id,
            name=d.name,
            description=d.description or "",
            case_count=d.case_count,
            created_at=_fmt(d.created_at),
            updated_at=_fmt(d.updated_at),
        )


class DatasetDetailOut(DatasetOut):
    samples: list[SampleOut] = Field(default_factory=list)


class DatasetListResponse(BaseModel):
    total: int
    items: list[DatasetOut]


class SampleListResponse(BaseModel):
    total: int
    items: list[SampleOut]


class TaskCreate(BaseModel):
    name: str = ""
    top_k: int = Field(default=10, ge=1, le=50)
    rerank_top_n: int = Field(default=6, ge=1, le=20)


class TaskOut(BaseModel):
    id: int
    dataset_id: int
    name: str
    status: str
    top_k: int
    rerank_top_n: int
    progress: int
    total_cases: int
    error: str
    created_at: str
    started_at: str
    finished_at: str

    @classmethod
    def from_task(cls, t) -> TaskOut:
        return cls(
            id=t.id,
            dataset_id=t.dataset_id,
            name=t.name,
            status=t.status,
            top_k=t.top_k,
            rerank_top_n=t.rerank_top_n,
            progress=t.progress,
            total_cases=t.total_cases,
            error=t.error or "",
            created_at=_fmt(t.created_at),
            started_at=_fmt(t.started_at),
            finished_at=_fmt(t.finished_at),
        )


class TaskListResponse(BaseModel):
    total: int
    items: list[TaskOut]


class MessageOut(BaseModel):
    message: str


class MetricCatalogOut(BaseModel):
    local_deterministic: list[str]
    judge_required: list[str]
    judge_status: str
