"""R3 知识库与分块业务服务：权限隔离、真实数据、安全删除。"""
from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.core.knowledge_scope import accessible_kb_ids, can_admin_kb, ensure_default_scope
from app.models.document import Document
from app.models.knowledge import ChunkRecord, KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User
from app.schemas.kb_document import KnowledgeBaseCreate, KnowledgeBaseUpdate

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def require_kb_access(db: Session, user: User, kb_id: int) -> KnowledgeBase:
    """返回知识库并校验当前用户可读；无权限或不存在抛统一错误。"""
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise api_error(404, "kb_not_found", "知识库不存在")
    if user.role != "admin":
        member = db.scalar(
            select(KnowledgeBaseMember).where(
                KnowledgeBaseMember.kb_id == kb_id,
                KnowledgeBaseMember.user_id == user.id,
            )
        )
        if member is None:
            raise api_error(403, "kb_forbidden", "无权访问该知识库")
    return kb


def require_kb_write(db: Session, user: User, kb_id: int) -> KnowledgeBase:
    """校验当前用户对该知识库有写权限（管理员或 write/admin 成员）。"""
    return _require_kb_write(db, user, kb_id)


def _require_kb_write(db: Session, user: User, kb_id: int) -> KnowledgeBase:
    kb = require_kb_access(db, user, kb_id)
    if not can_admin_kb(db, user, kb_id):
        raise api_error(403, "kb_write_forbidden", "无权管理该知识库")
    return kb


def _slugify(name: str, fallback: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return base[:80] or fallback


def kb_counts(db: Session, kb_id: int) -> tuple[int, int]:
    doc_count = (
        db.scalar(select(func.count()).select_from(Document).where(Document.kb_id == kb_id)) or 0
    )
    chunk_count = (
        db.scalar(
            select(func.count())
            .select_from(ChunkRecord)
            .where(ChunkRecord.kb_id == kb_id, ChunkRecord.active.is_(True))
        )
        or 0
    )
    return doc_count, chunk_count


def list_kbs(
    db: Session, user: User, search: str = "", page: int = 1, page_size: int = 20
) -> tuple[int, list[KnowledgeBase]]:
    if user.role == "admin":
        kb_ids = list(db.scalars(select(KnowledgeBase.id).order_by(KnowledgeBase.id)).all())
    else:
        kb_ids = accessible_kb_ids(db, user)
    if not kb_ids:
        return 0, []
    filters = [KnowledgeBase.id.in_(kb_ids)]
    if search:
        filters.append(KnowledgeBase.name.contains(search))
    total = (
        db.scalar(select(func.count()).select_from(KnowledgeBase).where(*filters)) or 0
    )
    kbs = db.scalars(
        select(KnowledgeBase)
        .where(*filters)
        .order_by(KnowledgeBase.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(kbs)


def create_kb(db: Session, user: User, payload: KnowledgeBaseCreate) -> KnowledgeBase:
    if payload.workspace_id:
        workspace = db.get(Workspace, payload.workspace_id)
        if workspace is None:
            raise api_error(400, "workspace_not_found", "指定的工作区不存在")
    else:
        # 复用默认工作区，确保其存在且不产生孤立工作区
        ensure_default_scope(db)
        workspace = db.scalar(select(Workspace).where(Workspace.slug == "default"))

    slug = payload.slug or _slugify(payload.name, f"kb-{user.id}")
    if not _SLUG_RE.match(slug):
        raise api_error(400, "invalid_slug", "slug 仅支持小写字母、数字与连字符")

    exists = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.workspace_id == workspace.id, KnowledgeBase.slug == slug
        )
    )
    if exists is not None:
        raise api_error(409, "kb_duplicate", "该工作区内已存在同名知识库")

    kb = KnowledgeBase(
        workspace_id=workspace.id,
        name=payload.name,
        slug=slug,
        description=payload.description or "",
    )
    db.add(kb)
    db.commit()
    db.refresh(kb)
    # 创建者自动成为管理员成员，普通用户仅能管理自己创建的知识库
    if user.role != "admin":
        db.add(KnowledgeBaseMember(kb_id=kb.id, user_id=user.id, permission="admin"))
        db.commit()
    return kb


def get_kb(db: Session, user: User, kb_id: int) -> KnowledgeBase:
    return require_kb_access(db, user, kb_id)


def update_kb(
    db: Session, user: User, kb_id: int, payload: KnowledgeBaseUpdate
) -> KnowledgeBase:
    kb = _require_kb_write(db, user, kb_id)
    if payload.name is not None:
        kb.name = payload.name
    if payload.description is not None:
        kb.description = payload.description
    db.commit()
    db.refresh(kb)
    return kb


def delete_kb(db: Session, user: User, kb_id: int) -> None:
    """删除知识库：存在关联文档时拒绝，避免级联误删。"""
    kb = _require_kb_write(db, user, kb_id)
    doc_count = (
        db.scalar(select(func.count()).select_from(Document).where(Document.kb_id == kb_id)) or 0
    )
    if doc_count:
        raise api_error(
            409,
            "kb_has_documents",
            f"知识库下仍有 {doc_count} 个文档，请先删除文档后再删除知识库",
            {"document_count": doc_count},
        )
    members = db.scalars(select(KnowledgeBaseMember).where(KnowledgeBaseMember.kb_id == kb_id)).all()
    for member in members:
        db.delete(member)
    # Members hold a FK to knowledge_bases; flush them first so SQLite enforces
    # the delete in dependency order instead of raising a FK constraint error.
    db.flush()
    db.delete(kb)
    db.commit()


def kb_stats(db: Session, user: User, kb_id: int) -> dict:
    kb = require_kb_access(db, user, kb_id)
    doc_count, chunk_count = kb_counts(db, kb_id)
    ready = (
        db.scalar(
            select(func.count()).select_from(Document).where(
                Document.kb_id == kb_id, Document.status == "ready"
            )
        )
        or 0
    )
    failed = (
        db.scalar(
            select(func.count()).select_from(Document).where(
                Document.kb_id == kb_id, Document.status == "failed"
            )
        )
        or 0
    )
    return {
        "id": kb.id,
        "document_count": doc_count,
        "chunk_count": chunk_count,
        "ready_documents": ready,
        "failed_documents": failed,
        "active_chunks": chunk_count,
    }


def list_kb_documents(
    db: Session, user: User, kb_id: int, search: str = "", page: int = 1, page_size: int = 20
) -> tuple[int, list[Document]]:
    require_kb_access(db, user, kb_id)
    filters = [Document.kb_id == kb_id]
    if search:
        filters.append(Document.filename.contains(search))
    total = db.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    docs = db.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(docs)


def kb_index_status(db: Session, user: User, kb_id: int) -> dict:
    """返回知识库索引状态：按文档索引 manifest 汇总。"""
    kb = require_kb_access(db, user, kb_id)
    docs = db.scalars(select(Document).where(Document.kb_id == kb_id)).all()
    from app.models.knowledge import IndexManifest

    indexed = 0
    building = 0
    failed = 0
    for doc in docs:
        if doc.active_version_id:
            manifest = db.scalar(
                select(IndexManifest).where(
                    IndexManifest.document_version_id == doc.active_version_id
                )
            )
            if manifest is None:
                failed += 1
            elif manifest.status == "published":
                indexed += 1
            elif manifest.status == "building":
                building += 1
            else:
                failed += 1
    return {
        "kb_id": kb.id,
        "document_count": len(docs),
        "indexed_documents": indexed,
        "building_documents": building,
        "failed_documents": failed,
        "status": "ready" if (indexed or not docs) else ("building" if building else "failed"),
    }


def list_chunks(
    db: Session,
    user: User,
    document_id: int | None = None,
    kb_id: int | None = None,
    search: str = "",
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, list[ChunkRecord]]:
    allowed_kb_ids = accessible_kb_ids(db, user)
    filters = [ChunkRecord.active.is_(True), ChunkRecord.kb_id.in_(allowed_kb_ids)]
    if document_id is not None:
        document = db.get(Document, document_id)
        if document is None:
            raise api_error(404, "document_not_found", "文档不存在")
        if document.kb_id is None or document.kb_id not in allowed_kb_ids:
            raise api_error(403, "document_forbidden", "无权访问该文档")
        filters.append(ChunkRecord.doc_id == document_id)
    if kb_id is not None:
        require_kb_access(db, user, kb_id)
        filters.append(ChunkRecord.kb_id == kb_id)
    if search:
        filters.append(ChunkRecord.text.contains(search))
    total = db.scalar(select(func.count()).select_from(ChunkRecord).where(*filters)) or 0
    chunks = db.scalars(
        select(ChunkRecord)
        .where(*filters)
        .order_by(ChunkRecord.doc_id, ChunkRecord.ordinal)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(chunks)


def get_chunk(db: Session, user: User, chunk_id: str) -> ChunkRecord:
    chunk = db.get(ChunkRecord, chunk_id)
    if chunk is None:
        raise api_error(404, "chunk_not_found", "分块不存在")
    require_kb_access(db, user, chunk.kb_id)
    return chunk


def chunk_metadata(db: Session, user: User, chunk_id: str) -> ChunkRecord:
    return get_chunk(db, user, chunk_id)


