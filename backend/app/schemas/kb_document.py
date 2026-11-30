"""R3 知识库 / 分块 / 文档 接口 Pydantic 模型。"""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, Field


def _fmt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


class PageMeta(BaseModel):
    total: int
    page: int
    page_size: int


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=80)
    description: str = ""
    workspace_id: int | None = None


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None


class KnowledgeBaseOut(BaseModel):
    id: int
    workspace_id: int
    name: str
    slug: str
    description: str
    document_count: int = 0
    chunk_count: int = 0
    created_at: str

    @classmethod
    def from_kb(cls, kb, document_count: int = 0, chunk_count: int = 0) -> KnowledgeBaseOut:
        return cls(
            id=kb.id,
            workspace_id=kb.workspace_id,
            name=kb.name,
            slug=kb.slug,
            description=kb.description or "",
            document_count=document_count,
            chunk_count=chunk_count,
            created_at=_fmt(kb.created_at),
        )


class KnowledgeBaseStatsOut(BaseModel):
    id: int
    document_count: int
    chunk_count: int
    ready_documents: int
    failed_documents: int
    active_chunks: int


class KnowledgeBaseListResponse(BaseModel):
    total: int
    items: list[KnowledgeBaseOut]


class KnowledgeBaseDetailOut(KnowledgeBaseOut):
    member_count: int = 0
    document_count: int = 0
    chunk_count: int = 0


class KnowledgeBaseMemberOut(BaseModel):
    id: int
    kb_id: int
    user_id: int
    username: str
    permission: str


class ChunkOut(BaseModel):
    chunk_id: str
    document_id: int
    document_version_id: int
    kb_id: int
    workspace_id: int
    ordinal: int
    text: str
    char_count: int
    page: int
    section: str
    kind: str
    active: bool
    created_at: str

    @classmethod
    def from_chunk(cls, c) -> ChunkOut:
        return cls(
            chunk_id=c.chunk_id,
            document_id=c.doc_id,
            document_version_id=c.document_version_id,
            kb_id=c.kb_id,
            workspace_id=c.workspace_id,
            ordinal=c.ordinal,
            text=c.text,
            char_count=c.char_count,
            page=c.page,
            section=c.section or "",
            kind=c.kind or "",
            active=c.active,
            created_at=_fmt(c.created_at),
        )


class ChunkListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ChunkOut]


class ChunkMetadataOut(BaseModel):
    chunk_id: str
    ordinal: int
    page: int
    section: str
    kind: str
    char_count: int
    document_id: int
    kb_id: int
    metadata: dict

    @classmethod
    def from_chunk(cls, c) -> ChunkMetadataOut:
        try:
            meta = json.loads(c.metadata_json or "{}")
        except (json.JSONDecodeError, TypeError):
            meta = {}
        return cls(
            chunk_id=c.chunk_id,
            ordinal=c.ordinal,
            page=c.page,
            section=c.section or "",
            kind=c.kind or "",
            char_count=c.char_count,
            document_id=c.doc_id,
            kb_id=c.kb_id,
            metadata=meta,
        )


class DocumentDetailOut(BaseModel):
    id: int
    filename: str
    file_type: str
    size: int
    chunk_count: int
    status: str
    error: str
    workspace_id: int | None
    kb_id: int | None
    active_version_id: int | None
    parser: str
    quality_score: float
    page_count: int
    created_at: str
    updated_at: str

    @classmethod
    def from_doc(cls, doc) -> DocumentDetailOut:
        return cls(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            size=doc.size,
            chunk_count=doc.chunk_count,
            status=doc.status,
            error=doc.error or "",
            workspace_id=doc.workspace_id,
            kb_id=doc.kb_id,
            active_version_id=doc.active_version_id,
            parser=doc.parser or "",
            quality_score=float(doc.quality_score or 0.0),
            page_count=doc.page_count or 0,
            created_at=_fmt(doc.created_at),
            updated_at=_fmt(getattr(doc, "updated_at", None)),
        )


class DocumentProcessingOut(BaseModel):
    """文档处理状态：解析、切块、索引真实进度。"""

    document_id: int
    status: str
    parser_status: str
    chunk_count: int
    index_status: str
    active_version_id: int | None
    error: str
    warnings: list[str]
    updated_at: str

    @classmethod
    def from_doc(cls, doc, index_status: str = "unknown") -> DocumentProcessingOut:
        try:
            warnings = json.loads(doc.warnings_json or "[]")
        except (json.JSONDecodeError, TypeError):
            warnings = []
        if doc.status == "ready":
            parser_status = "parsed"
        elif doc.status == "failed":
            parser_status = "failed"
        else:
            parser_status = "pending"
        return cls(
            document_id=doc.id,
            status=doc.status,
            parser_status=parser_status,
            chunk_count=doc.chunk_count,
            index_status=index_status,
            active_version_id=doc.active_version_id,
            error=doc.error or "",
            warnings=warnings,
            updated_at=_fmt(getattr(doc, "updated_at", None)),
        )


class MessageOut(BaseModel):
    message: str
