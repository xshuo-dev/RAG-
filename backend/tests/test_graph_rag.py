"""Graph RAG: deterministic construction, scoped expansion, and graceful fallback."""
import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.agent import graph_tool as graph_tool_module
from app.agent.graph_tool import GraphExpansionTool, entity_seeds_from_texts
from app.core.database import Base
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation
from app.models.knowledge import ChunkRecord, DocumentVersion
from app.services import document_service
from app.services.graph_service import (
    build_graph_for_version,
    canonical_hash,
    extract_entities,
    purge_graph_for_version,
)
from app.services.retrieval import RetrievalScope


@pytest.fixture()
def graph_env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'graph.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session = Session(engine)

    runtime_settings = SimpleNamespace(graph_enabled=True, graph_max_hops=2, graph_max_candidates=20)
    monkeypatch.setattr(document_service, "settings", runtime_settings)
    monkeypatch.setattr(graph_tool_module, "settings", runtime_settings)
    return session, runtime_settings


def _add_version(session, *, version_id, doc_id=1, kb_id=1, chunks=None):
    session.add(
        DocumentVersion(
            id=version_id,
            document_id=doc_id,
            version_number=1,
            content_sha256=hashlib.sha256(f"v{version_id}".encode()).hexdigest(),
            filename="policy.txt",
            status="ready",
        )
    )
    for index, text in enumerate(chunks or []):
        session.add(
            ChunkRecord(
                chunk_id=f"c{version_id}-{index}",
                document_version_id=version_id,
                doc_id=doc_id,
                kb_id=kb_id,
                workspace_id=1,
                ordinal=index,
                text=text,
                char_count=len(text),
                section="售后",
                kind="paragraph",
                content_hash=hashlib.sha256(text.encode()).hexdigest(),
                active=True,
            )
        )
    session.commit()


def _scope(version_ids, kb_ids=(1,), doc_ids=(1,)):
    return RetrievalScope(
        kb_ids=list(kb_ids),
        version_ids=list(version_ids),
        doc_ids=list(doc_ids),
        resolved_doc_ids=list(doc_ids),
        doc_name_map={doc_id: "policy.txt" for doc_id in doc_ids},
        profile="test",
        scope_hash="test-scope",
    )


def test_extract_entities_is_deterministic():
    text = "订单系统与库存系统需要联动，配送和售后都依赖物流系统。"
    first = [(item.name, item.kind) for item in extract_entities(text)]
    second = [(item.name, item.kind) for item in extract_entities(text)]
    assert first == second
    assert ("订单系统", "system") in first
    assert ("物流系统", "system") in first


def test_canonical_hash_normalizes():
    assert canonical_hash(" 订单  系统") == canonical_hash("订单 系统")


def test_build_graph_for_version_is_idempotent(graph_env):
    session, _ = graph_env
    _add_version(
        session,
        version_id=10,
        chunks=[
            "订单系统与库存系统联动，配送依赖物流系统。",
            "订单系统对接支付系统，客服负责售后与退换货。",
        ],
    )
    first = build_graph_for_version(session, 10)
    session.commit()
    second = build_graph_for_version(session, 10)
    session.commit()
    assert first.entity_count > 0
    assert second.entity_count == first.entity_count
    assert second.relation_count == first.relation_count
    entities = session.scalars(select(GraphEntity).where(GraphEntity.document_version_id == 10)).all()
    assert len(entities) == first.entity_count
    assert all(entity.document_version_id == 10 for entity in entities)


def test_graph_expansion_returns_in_scope_sources(graph_env):
    session, _ = graph_env
    _add_version(
        session,
        version_id=20,
        chunks=[
            "订单系统与库存系统联动，配送依赖物流系统。",
            "客服负责售后与退换货，退换货会触发库存调整。",
        ],
    )
    stats = build_graph_for_version(session, 20)
    session.commit()
    assert stats.entity_count > 0

    tool = GraphExpansionTool(session, _scope([20]))
    result = tool.run(["订单系统"])
    assert result.degraded is False
    assert "订单系统" in result.entities
    assert result.hops <= 2
    assert result.sources
    for source in result.sources:
        assert source.version_id == 20
        assert source.text


def test_graph_expansion_respects_scope_isolation(graph_env):
    session, _ = graph_env
    _add_version(session, version_id=30, doc_id=1, kb_id=1, chunks=["订单系统与库存系统联动。"])
    _add_version(session, version_id=31, doc_id=2, kb_id=2, chunks=["客服与售后处理流程。"])
    build_graph_for_version(session, 30)
    build_graph_for_version(session, 31)
    session.commit()

    tool = GraphExpansionTool(session, _scope([30], kb_ids=(1,), doc_ids=(1,)))
    result = tool.run(["订单系统", "客服"])
    assert result.sources
    assert all(source.version_id == 30 for source in result.sources)
    assert "客服" not in result.entities


def test_graph_expansion_disabled_falls_back(graph_env):
    session, settings = graph_env
    _add_version(session, version_id=40, chunks=["订单系统与库存系统联动。"])
    build_graph_for_version(session, 40)
    session.commit()
    settings.graph_enabled = False
    result = GraphExpansionTool(session, _scope([40])).run(["订单系统"])
    assert result.sources == []
    assert result.degraded is False
    assert result.warnings


def test_graph_expansion_failure_degrades_without_raising(graph_env, monkeypatch):
    session, _ = graph_env
    _add_version(session, version_id=50, chunks=["订单系统与库存系统联动。"])
    build_graph_for_version(session, 50)
    session.commit()

    def broken_scope_lookup(db, scope):
        raise RuntimeError("graph store unavailable")

    monkeypatch.setattr(graph_tool_module, "_scoped_entity_ids", broken_scope_lookup)
    result = GraphExpansionTool(session, _scope([50])).run(["订单系统"])
    assert result.degraded is True
    assert result.sources == []
    assert result.warnings


def test_purge_graph_for_version(graph_env):
    session, _ = graph_env
    _add_version(session, version_id=60, chunks=["订单系统与库存系统联动。"])
    build_graph_for_version(session, 60)
    session.commit()
    assert session.scalars(select(GraphEntity)).all()
    assert session.scalars(select(GraphRelation)).all()
    assert session.scalars(select(GraphEntityChunk)).all()
    purge_graph_for_version(session, 60)
    session.commit()
    assert session.scalars(select(GraphEntity)).all() == []
    assert session.scalars(select(GraphRelation)).all() == []
    assert session.scalars(select(GraphEntityChunk)).all() == []


def test_document_service_builds_graph_on_publish(graph_env, tmp_path, monkeypatch):
    session, settings = graph_env
    from app.models.document import Document
    from app.models.knowledge import IndexManifest

    monkeypatch.setattr(document_service, "embed_texts", lambda texts: [[0.1] * 8 for _ in texts])
    monkeypatch.setattr(document_service, "embedding_profile", lambda: "local_hash:v1:8")
    monkeypatch.setattr(document_service, "insert_index_chunks", MagicMock())

    document = Document(
        filename="policy.txt",
        file_type="txt",
        size=10,
        chunk_count=1,
        status="ready",
        workspace_id=1,
        kb_id=1,
    )
    session.add(document)
    session.commit()
    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        content_sha256="abc",
        filename="policy.txt",
        status="ready",
    )
    manifest = IndexManifest(document_version_id=0, collection="c", embedding_profile="p")
    session.add(version)
    session.add(manifest)
    session.commit()
    manifest.document_version_id = version.id
    session.add(
        ChunkRecord(
            chunk_id="cc1",
            document_version_id=version.id,
            doc_id=document.id,
            kb_id=1,
            workspace_id=1,
            ordinal=0,
            text="订单系统与库存系统联动，配送依赖物流系统。",
            char_count=20,
            content_hash="h",
            active=True,
        )
    )
    session.commit()

    document_service._publish_staged(
        session, document=document, version=version, manifest=manifest, chunks=[]
    )
    entities = session.scalars(select(GraphEntity)).all()
    assert entities
    assert all(entity.document_version_id == version.id for entity in entities)


def test_document_service_purges_graph_on_remove(graph_env, monkeypatch):
    session, _ = graph_env
    from app.models.document import Document

    monkeypatch.setattr(document_service, "delete_index_version", MagicMock())
    monkeypatch.setattr(document_service, "delete_index_document", MagicMock())
    monkeypatch.setattr(document_service, "delete_doc", MagicMock())

    document = Document(
        filename="policy.txt",
        file_type="txt",
        size=10,
        chunk_count=1,
        status="ready",
        workspace_id=1,
        kb_id=1,
    )
    session.add(document)
    session.commit()
    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        content_sha256="abc",
        filename="policy.txt",
        status="ready",
    )
    session.add(version)
    session.commit()
    session.add(
        GraphEntity(
            name="订单系统",
            kind="system",
            canonical_hash=canonical_hash("订单系统"),
            document_version_id=version.id,
            kb_id=1,
        )
    )
    session.commit()

    document_service.remove_document(session, document)
    assert session.scalars(select(GraphEntity)).all() == []


def test_entity_seeds_from_texts_deduplicates():
    seeds = entity_seeds_from_texts(
        ["订单系统与库存系统联动。", "订单系统对接支付系统。"]
    )
    assert seeds.count("订单系统") == 1
    assert "库存系统" in seeds
    assert "支付系统" in seeds
