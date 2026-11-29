"""Agent tools constrained to the caller's resolved retrieval scope."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.knowledge import ChunkRecord
from app.schemas.chat import SourceOut
from app.services.retrieval import RetrievalScope, run_scoped_retrieval


@dataclass(slots=True)
class ToolResult:
    tool: str
    query: str = ""
    sources: list[SourceOut] = field(default_factory=list)
    trace: dict = field(default_factory=dict)
    degraded: bool = False
    warnings: list[str] = field(default_factory=list)
    output: dict = field(default_factory=dict)


class KnowledgeSearchTool:
    name = "knowledge_search"

    def __init__(self, scope: RetrievalScope) -> None:
        self.scope = scope

    def run(self, query: str, *, top_k: int = 12, rerank_top_n: int = 6) -> ToolResult:
        result = run_scoped_retrieval(
            self.scope,
            query,
            top_k=top_k,
            rerank_top_n=rerank_top_n,
        )
        return ToolResult(
            tool=self.name,
            query=query,
            sources=result.sources,
            trace=result.trace,
            degraded=result.degraded,
            warnings=result.warnings,
            output={"selected": len(result.sources)},
        )


class DocumentOutlineTool:
    name = "document_outline"

    def __init__(self, db: Session, scope: RetrievalScope) -> None:
        self.db = db
        self.scope = scope

    def run(self, query: str = "", **_: object) -> ToolResult:
        if not self.scope.resolved_doc_ids:
            return ToolResult(tool=self.name, query=query, output={"documents": []})
        documents = list(
            self.db.scalars(
                select(Document).where(Document.id.in_(self.scope.resolved_doc_ids))
            ).all()
        )
        payload: list[dict] = []
        for document in documents:
            if document.active_version_id is None:
                continue
            chunks = self.db.scalars(
                select(ChunkRecord)
                .where(ChunkRecord.document_version_id == document.active_version_id)
                .order_by(ChunkRecord.ordinal)
            ).all()
            sections: list[dict] = []
            seen: set[tuple[str, int]] = set()
            for chunk in chunks:
                key = (chunk.section, chunk.page)
                if key in seen:
                    continue
                seen.add(key)
                sections.append(
                    {
                        "section": chunk.section,
                        "page": chunk.page,
                        "kind": chunk.kind,
                        "chunk_id": chunk.chunk_id,
                        "chars": chunk.char_count,
                    }
                )
            payload.append(
                {
                    "doc_id": document.id,
                    "filename": document.filename,
                    "version_id": document.active_version_id,
                    "sections": sections,
                }
            )
        return ToolResult(tool=self.name, query=query, output={"documents": payload})

