"""Document ingestion orchestration with versions, lineage, and atomic publication."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.knowledge_scope import ensure_default_scope
from app.core.milvus import (
    active_collection,
    delete_doc,
    delete_index_document,
    delete_index_version,
    insert_index_chunks,
)
from app.models.document import Document
from app.models.knowledge import ChunkRecord, DocumentVersion, IndexManifest
from app.observability.logs import get_logger
from app.services.document_intelligence import (
    DocumentIntelligenceError,
    ParsedDocument,
    parse_bytes,
)
from app.services.embedding import embed_texts, embedding_profile
from app.services.graph_service import build_graph_for_version, purge_graph_for_version
from app.services.knowledge_processing import (
    build_chunks,
    fail_version,
    next_version_number,
    publish_version,
    stage_chunks,
    version_storage_path,
)

logger = get_logger("rag.document")


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, DocumentIntelligenceError):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"[:1000]


def _duplicate_version(
    db: Session, *, document: Document, content_sha256: str
) -> DocumentVersion | None:
    return db.scalar(
        select(DocumentVersion)
        .join(Document, Document.active_version_id == DocumentVersion.id)
        .where(
            DocumentVersion.content_sha256 == content_sha256,
            Document.id != document.id,
            Document.kb_id == document.kb_id,
            Document.status == "ready",
        )
    )


def _create_version(
    db: Session,
    *,
    document: Document,
    parsed: ParsedDocument,
    destination: Path,
    content_size: int,
    number: int,
) -> tuple[DocumentVersion, IndexManifest]:
    version = DocumentVersion(
        document_id=document.id,
        version_number=number,
        content_sha256=parsed.sha256,
        filename=parsed.filename,
        mime_type=parsed.mime_type,
        size=content_size,
        file_path=str(destination),
        parser=parsed.parser,
        parser_version=parsed.parser_version,
        page_count=parsed.page_count,
        heading_count=parsed.heading_count,
        table_count=parsed.table_count,
        char_count=parsed.char_count,
        quality_score=parsed.quality_score,
        status="processing",
        error="",
        warnings_json=json.dumps(parsed.warnings, ensure_ascii=False),
        metadata_json=json.dumps(parsed.metadata, ensure_ascii=False),
    )
    db.add(version)
    db.flush()
    manifest = IndexManifest(
        document_version_id=version.id,
        collection=active_collection(),
        embedding_profile=embedding_profile(),
        chunk_count=0,
        status="building",
        error="",
    )
    db.add(manifest)
    db.flush()
    return version, manifest


def _publish_staged(
    db: Session,
    *,
    document: Document,
    version: DocumentVersion,
    manifest: IndexManifest,
    chunks: list[ChunkRecord],
    replace_existing: bool = False,
) -> None:
    """Embed first, then (optionally) replace vectors, then publish.

    Embedding is the step that can fail (missing credentials, provider timeout).
    Doing it **before** deleting existing vectors keeps a previously published
    version searchable when a rebuild fails, instead of silently emptying the
    document index while leaving ``document.status == "ready"``.
    """
    vectors = embed_texts([chunk.text for chunk in chunks])
    if len(vectors) != len(chunks):
        raise RuntimeError("Embedding result count does not match chunks")
    rows = [
        {
            "chunk_id": chunk.chunk_id,
            "doc_id": chunk.doc_id,
            "version_id": version.id,
            "kb_id": chunk.kb_id,
            "workspace_id": chunk.workspace_id,
            "text": chunk.text,
            "page": chunk.page,
            "section": chunk.section,
            "kind": chunk.kind,
            "content_hash": chunk.content_hash,
        }
        for chunk in chunks
    ]
    if replace_existing:
        delete_index_version(version.id)
    insert_index_chunks(rows, vectors)
    publish_version(db, document=document, version=version, manifest=manifest)
    if not getattr(settings, "graph_enabled", False):
        return
    # Run graph build in its own savepoint: a failure cannot leave partial rows,
    # and the explicit commit makes graph data durable instead of relying on the
    # audit write that happens to follow in the upload endpoint.
    try:
        with db.begin_nested():
            build_graph_for_version(db, version_id=version.id)
        db.commit()
    except Exception as exc:  # noqa: BLE001 graph build must never break publication
        db.rollback()
        logger.warning(
            "graph build failed for version",
            extra={
                "event": "graph_build_failed",
                "version_id": version.id,
                "error": _safe_error(exc),
            },
        )


def _ingest(
    db: Session,
    *,
    document: Document,
    filename: str,
    content: bytes,
) -> Document:
    version: DocumentVersion | None = None
    manifest: IndexManifest | None = None
    try:
        parsed = parse_bytes(filename, content)
        if parsed.ocr_required or parsed.quality_score < 0.05:
            raise DocumentIntelligenceError(
                "insufficient_text",
                "文档未提取到足够可索引文本，可能需要 OCR",
            )
        duplicate = _duplicate_version(
            db,
            document=document,
            content_sha256=parsed.sha256,
        )
        if duplicate is not None:
            raise DocumentIntelligenceError(
                "duplicate_document",
                f"相同内容已存在于文档 {duplicate.document_id} 的版本 {duplicate.version_number}",
            )

        number = next_version_number(db, document.id)
        destination = version_storage_path(document.id, number, parsed.filename)
        destination.write_bytes(content)
        version, manifest = _create_version(
            db,
            document=document,
            parsed=parsed,
            destination=destination,
            content_size=len(content),
            number=number,
        )
        drafts = build_chunks(parsed, f"{document.id}:{version.id}")
        if not drafts:
            raise DocumentIntelligenceError("empty_chunks", "文档未产生可索引分块")
        chunks = stage_chunks(db, version=version, document=document, drafts=drafts)
        db.commit()
        _publish_staged(
            db,
            document=document,
            version=version,
            manifest=manifest,
            chunks=chunks,
        )
    except Exception as exc:  # noqa: BLE001 ingestion failures are persisted for operators
        db.rollback()
        document = db.get(Document, document.id) or document
        if version is not None:
            version = db.get(DocumentVersion, version.id) or version
        if manifest is not None:
            manifest = db.get(IndexManifest, manifest.id) or manifest
        fail_version(
            db,
            document=document,
            version=version,
            manifest=manifest,
            error=_safe_error(exc),
        )
    db.refresh(document)
    return document


def create_and_process(
    db: Session,
    filename: str,
    content: bytes,
    *,
    uploaded_by: int | None = None,
    kb_id: int | None = None,
) -> Document:
    """Create a document and publish its first version, preserving failure records."""
    scope = ensure_default_scope(db)
    document = Document(
        filename=Path(filename).name,
        file_type=Path(filename).suffix.lstrip(".").lower(),
        size=len(content),
        chunk_count=0,
        status="processing",
        error="",
        workspace_id=scope.workspace_id,
        kb_id=kb_id or scope.id,
        uploaded_by=uploaded_by,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return _ingest(db, document=document, filename=filename, content=content)


def add_document_version(
    db: Session,
    document: Document,
    filename: str,
    content: bytes,
) -> Document:
    """Parse and stage a new version without replacing the active version until success."""
    document.status = "processing"
    db.commit()
    return _ingest(db, document=document, filename=filename, content=content)


def remove_document(db: Session, doc: Document) -> None:
    """Remove every version, vector, chunk, manifest, file, and relational record."""
    versions = db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
    ).all()
    for version in versions:
        delete_index_version(version.id)
    delete_index_document(doc.id)
    delete_doc(doc.id)
    for version in versions:
        if version.file_path:
            Path(version.file_path).unlink(missing_ok=True)
    version_ids = [version.id for version in versions]
    if version_ids:
        try:
            for version_id in version_ids:
                purge_graph_for_version(db, version_id)
        except Exception as exc:  # noqa: BLE001 graph cleanup is best-effort
            logger.warning(
                "graph cleanup failed for document",
                extra={
                    "event": "graph_cleanup_failed",
                    "document_id": doc.id,
                    "error": _safe_error(exc),
                },
            )
        db.execute(
            delete(IndexManifest).where(IndexManifest.document_version_id.in_(version_ids))
        )
        db.execute(
            delete(ChunkRecord).where(ChunkRecord.document_version_id.in_(version_ids))
        )
        db.execute(delete(DocumentVersion).where(DocumentVersion.id.in_(version_ids)))
    db.delete(doc)
    db.commit()


def rollback_to_version(db: Session, doc: Document, version_id: int) -> DocumentVersion:
    version = db.get(DocumentVersion, version_id)
    if version is None or version.document_id != doc.id:
        raise LookupError("版本不存在")
    if version.status != "ready":
        raise ValueError("只能回滚到已成功发布的版本")
    manifest = db.scalar(
        select(IndexManifest).where(IndexManifest.document_version_id == version.id)
    )
    if manifest is None:
        raise LookupError("版本索引清单不存在")
    publish_version(db, document=doc, version=version, manifest=manifest)
    return version


def rebuild_index(db: Session, doc: Document) -> None:
    """Recompute embeddings and rewrite vectors for the active version."""
    if not doc.active_version_id:
        raise ValueError("文档没有已发布版本")
    version = db.get(DocumentVersion, doc.active_version_id)
    manifest = db.scalar(
        select(IndexManifest).where(IndexManifest.document_version_id == doc.active_version_id)
    )
    if version is None or manifest is None:
        raise LookupError("活动版本或索引清单不存在")
    chunks = db.scalars(
        select(ChunkRecord)
        .where(ChunkRecord.document_version_id == version.id)
        .order_by(ChunkRecord.ordinal)
    ).all()
    _publish_staged(
        db,
        document=doc,
        version=version,
        manifest=manifest,
        chunks=list(chunks),
        replace_existing=True,
    )


def retry_parse(db: Session, doc: Document) -> Document:
    """重试解析：从最近一次版本的存储文件重新解析、切块、索引。

    失败文档可安全重试；没有可用版本文件时给出明确错误，不静默清空数据。
    """
    if not doc.active_version_id:
        latest = db.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version_number.desc())
        )
    else:
        latest = db.get(DocumentVersion, doc.active_version_id)
    if latest is None or not latest.file_path:
        raise ValueError("文档没有可重试的已存储文件")
    content = Path(latest.file_path).read_bytes()
    return _ingest(db, document=doc, filename=latest.filename, content=content)
