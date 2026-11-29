"""Authorized retrieval scope resolution shared by chat and search APIs."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.knowledge_scope import accessible_kb_ids
from app.models.document import Document
from app.models.user import User
from app.services.embedding import embedding_profile
from app.services.query_understanding import analyze_query
from app.services.rag_service import AdvancedRetrieval, advanced_retrieve, retrieval_scope_hash


class RetrievalScopeError(Exception):
    """Base class for explicit, client-safe scope failures."""

    status_code = 400


class RetrievalScopeForbidden(RetrievalScopeError):
    status_code = 403


class RetrievalScopeNotFound(RetrievalScopeError):
    status_code = 404


class RetrievalScopeNotReady(RetrievalScopeError):
    status_code = 409


@dataclass(slots=True)
class RetrievalScope:
    kb_ids: list[int]
    version_ids: list[int]
    doc_ids: list[int]
    resolved_doc_ids: list[int]
    doc_name_map: dict[int, str]
    profile: str
    scope_hash: str
    messages: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.kb_ids or not self.version_ids


def _unique(values: list[int] | None) -> list[int]:
    return sorted({int(value) for value in values or []})


def resolve_retrieval_scope(
    db: Session,
    user: User,
    *,
    kb_ids: list[int] | None = None,
    doc_ids: list[int] | None = None,
) -> RetrievalScope:
    """Resolve the exact version set a user may search.

    Raises a typed error when the request asks for an out-of-scope knowledge base
    or document instead of silently widening or narrowing the search.
    """
    allowed = set(accessible_kb_ids(db, user))
    requested_kbs = _unique(kb_ids)
    if requested_kbs:
        denied = [kb_id for kb_id in requested_kbs if kb_id not in allowed]
        if denied:
            raise RetrievalScopeForbidden("无权访问请求的知识库")
        selected_kbs = requested_kbs
    else:
        selected_kbs = sorted(allowed)

    profile = embedding_profile()
    if not selected_kbs:
        return RetrievalScope(
            kb_ids=[],
            version_ids=[],
            doc_ids=_unique(doc_ids),
            resolved_doc_ids=[],
            doc_name_map={},
            profile=profile,
            scope_hash=retrieval_scope_hash([], [], doc_ids, profile=profile),
            messages=["当前用户没有可检索的知识库"],
        )

    requested_docs = _unique(doc_ids)
    ready_filter = (
        Document.status == "ready",
        Document.active_version_id.is_not(None),
        Document.kb_id.in_(selected_kbs),
    )
    if requested_docs:
        documents = list(
            db.scalars(select(Document).where(Document.id.in_(requested_docs))).all()
        )
        found = {document.id: document for document in documents}
        missing = [doc_id for doc_id in requested_docs if doc_id not in found]
        if missing:
            raise RetrievalScopeNotFound("文档不存在")
        denied_docs = [
            document.id
            for document in documents
            if document.kb_id is None or document.kb_id not in selected_kbs
        ]
        if denied_docs:
            raise RetrievalScopeForbidden("无权访问请求的文档")
        not_ready = [
            document.id
            for document in documents
            if document.status != "ready" or document.active_version_id is None
        ]
        if not_ready:
            raise RetrievalScopeNotReady("文档尚未发布或未就绪")
        scoped_docs = documents
    else:
        scoped_docs = list(db.scalars(select(Document).where(*ready_filter)).all())

    version_ids = sorted(
        {
            int(document.active_version_id)
            for document in scoped_docs
            if document.active_version_id is not None
        }
    )
    scoped_doc_ids = sorted(document.id for document in scoped_docs)
    messages: list[str] = []
    if not version_ids:
        messages.append("所选知识库没有已发布的文档版本")
    return RetrievalScope(
        kb_ids=selected_kbs,
        version_ids=version_ids,
        doc_ids=requested_docs,
        resolved_doc_ids=scoped_doc_ids,
        doc_name_map={document.id: document.filename for document in scoped_docs},
        profile=profile,
        scope_hash=retrieval_scope_hash(
            selected_kbs,
            version_ids,
            requested_docs or None,
            profile=profile,
        ),
        messages=messages,
    )


def run_scoped_retrieval(
    scope: RetrievalScope,
    query: str,
    *,
    top_k: int | None = None,
    rerank_top_n: int | None = None,
    base_embedding: list[float] | None = None,
) -> AdvancedRetrieval:
    if scope.empty:
        analysis = analyze_query(query)
        return AdvancedRetrieval(
            sources=[],
            context="",
            analysis=analysis,
            trace={
                "empty_scope": True,
                "version_ids": scope.version_ids,
                "kb_ids": scope.kb_ids,
                "selected": 0,
                "degraded": False,
            },
            degraded=False,
            warnings=list(scope.messages),
        )
    return advanced_retrieve(
        query,
        scope.doc_name_map,
        version_ids=scope.version_ids,
        kb_ids=scope.kb_ids,
        doc_ids=scope.doc_ids or None,
        top_k=top_k,
        rerank_top_n=rerank_top_n,
        base_embedding=base_embedding,
    )
