"""知识库文档 Pydantic 模型。"""
from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int
    filename: str
    file_type: str
    size: int
    chunk_count: int
    status: str
    error: str
    created_at: str
    updated_at: str = ""
    workspace_id: int | None = None
    kb_id: int | None = None
    active_version_id: int | None = None
    parser: str = ""
    quality_score: float = 0.0
    page_count: int = 0

    @classmethod
    def from_doc(cls, doc) -> "DocumentOut":
        return cls(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            size=doc.size,
            chunk_count=doc.chunk_count,
            status=doc.status,
            error=doc.error or "",
            created_at=doc.created_at.strftime("%Y-%m-%d %H:%M") if doc.created_at else "",
            updated_at=(
                doc.updated_at.strftime("%Y-%m-%d %H:%M")
                if getattr(doc, "updated_at", None)
                else ""
            ),
            workspace_id=getattr(doc, "workspace_id", None),
            kb_id=getattr(doc, "kb_id", None),
            active_version_id=getattr(doc, "active_version_id", None),
            parser=getattr(doc, "parser", "") or "",
            quality_score=float(getattr(doc, "quality_score", 0.0) or 0.0),
            page_count=int(getattr(doc, "page_count", 0) or 0),
        )


class DocumentListResponse(BaseModel):
    """文档分页列表响应：总数 + 当前页条目。"""

    total: int
    items: list[DocumentOut]


class DocumentVersionOut(BaseModel):
    id: int
    document_id: int
    version_number: int
    content_sha256: str
    filename: str
    mime_type: str
    size: int
    parser: str
    parser_version: str
    page_count: int
    heading_count: int
    table_count: int
    char_count: int
    quality_score: float
    status: str
    error: str
    warnings: list[str]
    active: bool
    created_at: str
    published_at: str

    @classmethod
    def from_version(cls, version, active_version_id: int | None) -> "DocumentVersionOut":
        import json

        try:
            warnings = json.loads(version.warnings_json or "[]")
        except (json.JSONDecodeError, TypeError):
            warnings = []
        return cls(
            id=version.id,
            document_id=version.document_id,
            version_number=version.version_number,
            content_sha256=version.content_sha256,
            filename=version.filename,
            mime_type=version.mime_type,
            size=version.size,
            parser=version.parser,
            parser_version=version.parser_version,
            page_count=version.page_count,
            heading_count=version.heading_count,
            table_count=version.table_count,
            char_count=version.char_count,
            quality_score=version.quality_score,
            status=version.status,
            error=version.error,
            warnings=warnings,
            active=version.id == active_version_id,
            created_at=(
                version.created_at.strftime("%Y-%m-%d %H:%M") if version.created_at else ""
            ),
            published_at=(
                version.published_at.strftime("%Y-%m-%d %H:%M")
                if version.published_at
                else ""
            ),
        )
