"""Knowledge processing integration with real SQLite and controlled providers."""
import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.database import Base
from app.models.document import Document
from app.models.knowledge import ChunkRecord, DocumentVersion, IndexManifest
from app.services import document_service, knowledge_processing
from app.services.document_intelligence import DocumentIntelligenceError, ParsedBlock, ParsedDocument


def _parsed(text: str) -> ParsedDocument:
    digest = hashlib.sha256(text.encode()).hexdigest()
    return ParsedDocument(
        filename="policy.txt",
        extension="txt",
        mime_type="text/plain",
        text=text,
        blocks=[ParsedBlock(kind="paragraph", text=text, page=1, section="售后")],
        page_count=1,
        table_count=0,
        heading_count=0,
        char_count=len(text),
        quality_score=0.9,
        parser="plain_text",
        parser_version="1.0.0",
        sha256=digest,
        warnings=[],
    )


@pytest.fixture()
def processing_env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'processing.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session = Session(engine)

    runtime_settings = SimpleNamespace(
        upload_abs=str(tmp_path / "uploads"),
        index_collection="test_chunks",
        chunk_size=200,
        chunk_overlap=20,
        min_chunk_chars=10,
        embedding_dimension=8,
    )
    monkeypatch.setattr(document_service, "settings", runtime_settings)
    monkeypatch.setattr(knowledge_processing, "settings", runtime_settings)
    monkeypatch.setattr(document_service, "embedding_profile", lambda: "local_hash:v1:8")
    monkeypatch.setattr(document_service, "embed_texts", lambda texts: [[0.1] * 8 for _ in texts])
    monkeypatch.setattr(document_service, "insert_index_chunks", MagicMock())
    monkeypatch.setattr(knowledge_processing, "delete_index_version", MagicMock())
    monkeypatch.setattr(document_service, "delete_index_version", MagicMock())
    monkeypatch.setattr(document_service, "delete_index_document", MagicMock())
    yield session, runtime_settings
    session.close()
    engine.dispose()


def test_create_and_process_publishes_version(processing_env, monkeypatch):
    db, _ = processing_env
    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: _parsed("支持七天无理由退货。" * 5))
    doc = document_service.create_and_process(db, "policy.txt", b"source")
    assert doc.status == "ready"
    assert doc.active_version_id
    assert doc.chunk_count >= 1
    version = db.get(DocumentVersion, doc.active_version_id)
    assert version.status == "ready"
    assert db.scalar(select(IndexManifest).where(IndexManifest.document_version_id == version.id)).status == "published"
    chunks = db.scalars(select(ChunkRecord).where(ChunkRecord.document_version_id == version.id)).all()
    assert chunks and all(chunk.active for chunk in chunks)
    assert Path(version.file_path).exists()


def test_parse_failure_is_persisted(processing_env, monkeypatch):
    db, _ = processing_env

    def fail(_filename, _content):
        raise DocumentIntelligenceError("invalid_pdf", "bad pdf")

    monkeypatch.setattr(document_service, "parse_bytes", fail)
    doc = document_service.create_and_process(db, "x.pdf", b"bad")
    assert doc.status == "failed"
    assert "invalid_pdf" in doc.error
    assert doc.active_version_id is None


def test_duplicate_content_is_rejected(processing_env, monkeypatch):
    db, _ = processing_env
    parsed = _parsed("完全相同的知识文档内容。" * 8)
    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: parsed)
    first = document_service.create_and_process(db, "a.txt", b"same")
    second = document_service.create_and_process(db, "b.txt", b"same")
    assert first.status == "ready"
    assert second.status == "failed"
    assert "duplicate_document" in second.error


def test_rollback_and_failed_update_keep_previous_active_version(processing_env, monkeypatch):
    db, _ = processing_env
    v1 = _parsed("第一版售后政策，支持七天退货。" * 5)
    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: v1)
    doc = document_service.create_and_process(db, "policy.txt", b"v1")
    v1_id = doc.active_version_id

    v2 = _parsed("第二版售后政策，支持十五天退货。" * 5)
    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: v2)
    doc = document_service.add_document_version(db, doc, "policy.txt", b"v2")
    v2_id = doc.active_version_id
    assert v2_id != v1_id

    document_service.rollback_to_version(db, doc, v1_id)
    db.refresh(doc)
    assert doc.active_version_id == v1_id
    assert db.get(DocumentVersion, v1_id).status == "ready"

    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: _parsed("第三版内容。" * 10))

    def fail_embed(_texts):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(document_service, "embed_texts", fail_embed)
    doc = document_service.add_document_version(db, doc, "policy.txt", b"v3")
    assert doc.status == "ready"
    assert doc.active_version_id == v1_id
    failed = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
    ).first()
    assert failed.status == "failed"


def test_remove_document_cleans_versions(processing_env, monkeypatch):
    db, _ = processing_env
    monkeypatch.setattr(document_service, "parse_bytes", lambda filename, content: _parsed("删除测试内容。" * 10))
    doc = document_service.create_and_process(db, "remove.txt", b"data")
    doc_id = doc.id
    document_service.remove_document(db, doc)
    assert db.get(Document, doc_id) is None
    assert db.scalar(select(IndexManifest).where(IndexManifest.document_version_id.is_not(None))) is None
