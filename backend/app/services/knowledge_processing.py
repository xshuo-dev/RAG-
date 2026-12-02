"""Stable chunking, version publication, rollback, and index lifecycle helpers."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.milvus import delete_index_version, insert_index_chunks
from app.models.document import Document
from app.models.knowledge import ChunkRecord, DocumentVersion, IndexManifest
from app.services.document_intelligence import ParsedBlock, ParsedDocument
from app.services.embedding import embed_texts, embedding_profile


@dataclass(slots=True)
class ChunkDraft:
    chunk_id: str
    ordinal: int
    text: str
    content_hash: str
    page: int
    section: str
    kind: str
    metadata: dict


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _split_block(block: ParsedBlock) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
    )
    parts = [part.strip() for part in splitter.split_text(block.text) if part.strip()]
    merged: list[str] = []
    for part in parts:
        if merged and len(part) < settings.min_chunk_chars:
            candidate = f"{merged[-1]}\n{part}"
            if len(candidate) <= int(settings.chunk_size * 1.5):
                merged[-1] = candidate
                continue
        merged.append(part)
    return merged


def build_chunks(parsed: ParsedDocument, version_seed: str) -> list[ChunkDraft]:
    """Split structured blocks while preserving page, section, and kind lineage.

    ``version_seed`` must be unique per document version (e.g. ``f"{doc_id}:{version_id}"``),
    otherwise identical text produces identical ``chunk_id`` values and collides with the
    ``chunks.chunk_id`` primary key across documents, knowledge bases, and re-ingests.
    """
    drafts: list[ChunkDraft] = []
    seen: set[str] = set()
    ordinal = 0
    for block in parsed.blocks:
        for text in _split_block(block):
            content_hash = _sha256(text)
            if content_hash in seen:
                continue
            seen.add(content_hash)
            chunk_id = hashlib.sha256(
                f"{version_seed}:{ordinal}:{content_hash}".encode()
            ).hexdigest()[:32]
            metadata = {
                "parser": parsed.parser,
                "parser_version": parsed.parser_version,
                **block.metadata,
            }
            drafts.append(
                ChunkDraft(
                    chunk_id=chunk_id,
                    ordinal=ordinal,
                    text=text,
                    content_hash=content_hash,
                    page=block.page or 0,
                    section=block.section or "",
                    kind=block.kind,
                    metadata=metadata,
                )
            )
            ordinal += 1
    return drafts


def next_version_number(db: Session, document_id: int) -> int:
    current = db.scalar(
        select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.document_id == document_id
        )
    )
    return int(current or 0) + 1


def version_storage_path(doc_id: int, version_number: int, filename: str) -> Path:
    root = Path(settings.upload_abs) / str(doc_id)
    root.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    return root / f"v{version_number}_{safe_name}"


def stage_chunks(
    db: Session,
    *,
    version: DocumentVersion,
    document: Document,
    drafts: list[ChunkDraft],
) -> list[ChunkRecord]:
    records = [
        ChunkRecord(
            chunk_id=draft.chunk_id,
            document_version_id=version.id,
            doc_id=document.id,
            kb_id=int(document.kb_id or 0),
            workspace_id=int(document.workspace_id or 0),
            ordinal=draft.ordinal,
            text=draft.text,
            char_count=len(draft.text),
            page=draft.page,
            section=draft.section[:512],
            kind=draft.kind,
            content_hash=draft.content_hash,
            metadata_json=json.dumps(draft.metadata, ensure_ascii=False),
            active=False,
        )
        for draft in drafts
    ]
    db.add_all(records)
    db.flush()
    return records


def build_and_publish_index(
    db: Session,
    *,
    document: Document,
    version: DocumentVersion,
    chunks: list[ChunkRecord],
    manifest: IndexManifest,
) -> None:
    """Embed, write, and atomically publish a version in the relational catalog."""
    vectors = embed_texts([chunk.text for chunk in chunks])
    if vectors and len(vectors[0]) != settings.embedding_dimension:
        raise ValueError("Embedding dimension differs from configured index dimension")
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
    insert_index_chunks(rows, vectors)
    publish_version(db, document=document, version=version, manifest=manifest)


def publish_version(
    db: Session,
    *,
    document: Document,
    version: DocumentVersion,
    manifest: IndexManifest,
) -> None:
    previous_version_id = document.active_version_id
    if previous_version_id and previous_version_id != version.id:
        db.execute(
            update(ChunkRecord)
            .where(ChunkRecord.document_version_id == previous_version_id)
            .values(active=False)
        )
    db.execute(
        update(ChunkRecord)
        .where(ChunkRecord.document_version_id == version.id)
        .values(active=True)
    )
    now = datetime.now(UTC)
    version.status = "ready"
    version.error = ""
    version.published_at = now
    manifest.status = "published"
    manifest.published_at = now
    manifest.error = ""
    manifest.chunk_count = int(
        db.scalar(
            select(func.count())
            .select_from(ChunkRecord)
            .where(ChunkRecord.document_version_id == version.id)
        )
        or 0
    )
    document.active_version_id = version.id
    document.filename = version.filename
    document.file_type = Path(version.filename).suffix.lstrip(".").lower() or document.file_type
    document.size = version.size
    document.chunk_count = manifest.chunk_count
    document.content_sha256 = version.content_sha256
    document.parser = version.parser
    document.quality_score = version.quality_score
    document.page_count = version.page_count
    document.warnings_json = version.warnings_json
    document.status = "ready"
    document.error = ""
    document.updated_at = now
    db.commit()
    db.refresh(document)
    db.refresh(version)


def fail_version(
    db: Session,
    *,
    document: Document,
    version: DocumentVersion | None,
    manifest: IndexManifest | None,
    error: str,
) -> None:
    message = error[:1000]
    if version is not None:
        try:
            delete_index_version(version.id)
        except Exception:  # noqa: BLE001 cleanup is best-effort; failure remains recorded
            pass
        version.status = "failed"
        version.error = message
    if manifest is not None:
        manifest.status = "failed"
        manifest.error = message
    if document.active_version_id is None:
        document.status = "failed"
        document.error = message
    else:
        document.status = "ready"
        document.error = message
    db.commit()


def ready(version: DocumentVersion, manifest: IndexManifest) -> None:
    version.status = "ready"
    manifest.status = "published"


def index_profile() -> str:
    return embedding_profile()
