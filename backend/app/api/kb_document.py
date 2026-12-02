"""R3 知识库 / 分块 / 文档处理状态路由。"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import api_error
from app.core.security import get_current_user
from app.models.document import Document
from app.models.knowledge import IndexManifest, KnowledgeBaseMember
from app.models.user import User
from app.observability.audit import record_audit
from app.schemas.kb_document import (
    ChunkListResponse,
    ChunkMetadataOut,
    ChunkOut,
    DocumentDetailOut,
    DocumentProcessingOut,
    KnowledgeBaseCreate,
    KnowledgeBaseDetailOut,
    KnowledgeBaseListResponse,
    KnowledgeBaseOut,
    KnowledgeBaseStatsOut,
    KnowledgeBaseUpdate,
    MessageOut,
)
from app.services import knowledge_service as kb_svc
from app.services.document_service import retry_parse

router = APIRouter(prefix="/api/knowledge-bases", tags=["知识库"])


def _kb_out(db: Session, kb) -> KnowledgeBaseOut:
    doc_count, chunk_count = kb_svc.kb_counts(db, kb.id)
    return KnowledgeBaseOut.from_kb(kb, doc_count, chunk_count)


@router.get("", response_model=KnowledgeBaseListResponse)
def list_knowledge_bases(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """列出当前用户可访问的知识库（分页 + 搜索 + 真实统计）。"""
    total, kbs = kb_svc.list_kbs(db, user, search, page, page_size)
    return KnowledgeBaseListResponse(
        total=total, items=[_kb_out(db, kb) for kb in kbs]
    )


@router.post("", response_model=KnowledgeBaseOut, status_code=201)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    kb = kb_svc.create_kb(db, user, payload)
    record_audit(
        db,
        action="knowledge_base.create",
        resource_type="knowledge_base",
        resource_id=kb.id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return _kb_out(db, kb)


@router.get("/{kb_id}", response_model=KnowledgeBaseDetailOut)
def get_knowledge_base(
    kb_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    kb = kb_svc.get_kb(db, user, kb_id)
    stats = kb_svc.kb_stats(db, user, kb_id)
    out = _kb_out(db, kb)
    member_count = (
        db.scalar(
            select(func.count())
            .select_from(KnowledgeBaseMember)
            .where(KnowledgeBaseMember.kb_id == kb_id)
        )
        or 0
    )
    return KnowledgeBaseDetailOut(
        id=out.id,
        workspace_id=out.workspace_id,
        name=out.name,
        slug=out.slug,
        description=out.description,
        member_count=member_count,
        document_count=stats["document_count"],
        chunk_count=stats["chunk_count"],
        created_at=out.created_at,
    )


@router.put("/{kb_id}", response_model=KnowledgeBaseOut)
def update_knowledge_base(
    kb_id: int,
    payload: KnowledgeBaseUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    kb = kb_svc.update_kb(db, user, kb_id, payload)
    record_audit(
        db,
        action="knowledge_base.update",
        resource_type="knowledge_base",
        resource_id=kb.id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return _kb_out(db, kb)


@router.delete("/{kb_id}", response_model=MessageOut)
def delete_knowledge_base(
    kb_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    kb_svc.delete_kb(db, user, kb_id)
    record_audit(
        db,
        action="knowledge_base.delete",
        resource_type="knowledge_base",
        resource_id=kb_id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return MessageOut(message="知识库已删除")


@router.get("/{kb_id}/stats", response_model=KnowledgeBaseStatsOut)
def knowledge_base_stats(
    kb_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return KnowledgeBaseStatsOut(**kb_svc.kb_stats(db, user, kb_id))


@router.get("/{kb_id}/documents")
def knowledge_base_documents(
    kb_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    total, docs = kb_svc.list_kb_documents(db, user, kb_id, search, page, page_size)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [DocumentDetailOut.from_doc(d).model_dump() for d in docs],
    }


@router.get("/{kb_id}/index-status")
def knowledge_base_index_status(
    kb_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return kb_svc.kb_index_status(db, user, kb_id)


# ---------------- Chunk 路由（独立前缀） ----------------

chunk_router = APIRouter(prefix="/api/chunks", tags=["分块"])


@chunk_router.get("", response_model=ChunkListResponse)
def list_chunks(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    document_id: int | None = Query(default=None),
    kb_id: int | None = Query(default=None),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """分块列表：按文档/知识库筛选、关键词过滤、分页，数据来自真实索引记录。"""
    total, chunks = kb_svc.list_chunks(
        db, user, document_id=document_id, kb_id=kb_id, search=search, page=page, page_size=page_size
    )
    return ChunkListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[ChunkOut.from_chunk(c) for c in chunks],
    )


@chunk_router.get("/{chunk_id}", response_model=ChunkOut)
def get_chunk(
    chunk_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    chunk = kb_svc.get_chunk(db, user, chunk_id)
    return ChunkOut.from_chunk(chunk)


@chunk_router.get("/{chunk_id}/metadata", response_model=ChunkMetadataOut)
def get_chunk_metadata(
    chunk_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    chunk = kb_svc.chunk_metadata(db, user, chunk_id)
    return ChunkMetadataOut.from_chunk(chunk)


# ---------------- 文档处理状态路由（复用文档前缀） ----------------

document_router = APIRouter(prefix="/api/documents", tags=["文档处理"])


def _load_doc_with_access(db: Session, user: User, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise api_error(404, "document_not_found", "文档不存在")
    if user.role != "admin":
        if doc.kb_id is not None:
            kb_svc.require_kb_access(db, user, doc.kb_id)
        else:
            raise api_error(403, "document_forbidden", "无权访问该文档")
    return doc


def _index_status_for(db: Session, doc: Document) -> str:
    if not doc.active_version_id:
        return "unknown"
    manifest = db.scalar(
        select(IndexManifest).where(IndexManifest.document_version_id == doc.active_version_id)
    )
    return manifest.status if manifest else "unknown"


@document_router.get("/{doc_id}/processing", response_model=DocumentProcessingOut)
def document_processing(
    doc_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """文档处理状态：解析、切块、索引真实进度，失败原因可读。"""
    doc = _load_doc_with_access(db, user, doc_id)
    return DocumentProcessingOut.from_doc(doc, _index_status_for(db, doc))


@document_router.get("/{doc_id}/detail", response_model=DocumentDetailOut)
def document_detail(
    doc_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """文档详情：元信息 + 真实处理状态。"""
    doc = _load_doc_with_access(db, user, doc_id)
    return DocumentDetailOut.from_doc(doc)


@document_router.post("/{doc_id}/retry-parse", response_model=DocumentProcessingOut)
def retry_document_parse(
    doc_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    """重试解析：重新触发解析与切块（需要该知识库写权限）。"""
    doc = _load_doc_with_access(db, user, doc_id)
    if user.role != "admin" and (doc.kb_id is None or not kb_svc.can_admin_kb(db, user, doc.kb_id)):
        raise api_error(403, "document_write_forbidden", "无权对该文档执行重解析")
    try:
        retry_parse(db, doc)
    except ValueError as exc:
        raise api_error(409, "document_not_retryable", str(exc)) from exc
    record_audit(
        db,
        action="document.retry_parse",
        resource_type="document",
        resource_id=doc.id,
        actor_id=user.id,
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    db.refresh(doc)
    return DocumentProcessingOut.from_doc(doc, _index_status_for(db, doc))

