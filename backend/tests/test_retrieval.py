"""P3 retrieval unit tests: query analysis, fusion, MMR, citations, scope, cache keys."""
import time

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core import milvus
from app.core.database import Base
from app.models.document import Document
from app.models.knowledge import KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User
from app.services import rag_service
from app.services.citations import validate_citations
from app.services.embedding import embedding_profile
from app.services.provider_errors import ProviderHTTPError
from app.services.query_understanding import analyze_query
from app.services.rag_service import _fuse_rankings, _mmr, retrieval_scope_hash
from app.services.rerank import rerank
from app.services.retrieval import (
    RetrievalScopeForbidden,
    RetrievalScopeNotFound,
    resolve_retrieval_scope,
)


def _hit(chunk_id: str, text: str, score: float) -> dict:
    return {
        "chunk_id": chunk_id,
        "text": text,
        "doc_id": 1,
        "version_id": 1,
        "kb_id": 1,
        "page": 0,
        "section": "",
        "kind": "paragraph",
        "content_hash": chunk_id,
        "channel_score": score,
    }


def test_query_analysis_decomposes_and_expands():
    analysis = analyze_query("退货政策；物流多久到？")
    assert len(analysis.subqueries) == 2
    assert analysis.intent == "after_sales"
    assert "退款" in analysis.expansions
    assert analysis.normalized.startswith("退货政策")


def test_weighted_rrf_prefers_higher_weight_channel():
    a = _hit("a", "文档 A", 0.9)
    b = _hit("b", "文档 B", 0.8)
    fused = _fuse_rankings([([a, b], 2.0), ([b, a], 1.0)], k=60)
    assert [item["chunk_id"] for item in fused] == ["a", "b"]
    assert fused[0]["fused_score"] > fused[1]["fused_score"]


def test_mmr_skips_near_duplicate_in_favor_of_diverse_chunk():
    candidates = [
        _hit("a1", "退货 退款 七天 无理由", 0.9),
        _hit("a2", "七天 退款 退货 无理由", 0.8),
        _hit("b", "物流 发货 快递 配送", 0.7),
        _hit("c", "电池 续航 充电", 0.6),
    ]
    selected = _mmr(candidates, limit=2)
    assert [item["chunk_id"] for item in selected] == ["a1", "b"]


def test_citation_validator_tracks_invalid_and_uncited():
    valid = validate_citations("支持退货 [1]，运费 [2]。", 2)
    assert valid.valid is True
    assert valid.cited == [1, 2]
    assert valid.uncited_sources == []

    invalid = validate_citations("引用不存在的资料 [3]。", 2)
    assert invalid.valid is False
    assert invalid.invalid == [3]
    assert invalid.uncited_sources == [1, 2]


def test_scope_hash_isolated_by_kb_version_doc_and_profile():
    base = retrieval_scope_hash([1], [10], [100], profile="p1")
    assert base == retrieval_scope_hash([1], [10], [100], profile="p1")
    assert base != retrieval_scope_hash([2], [10], [100], profile="p1")
    assert base != retrieval_scope_hash([1], [11], [100], profile="p1")
    assert base != retrieval_scope_hash([1], [10], [101], profile="p1")
    assert base != retrieval_scope_hash([1], [10], [100], profile="p2")
    assert embedding_profile()


def test_scoped_cache_lookup_and_insert_filter_by_scope(monkeypatch):
    searched: dict = {}
    inserted: dict = {}

    class FakeClient:
        def search(self, collection, **kwargs):
            searched.update(kwargs)
            return [[{"distance": 0.95, "entity": {"answer": "答案", "sources_json": "[]", "query": "问题"}}]]

        def insert(self, collection, rows):
            inserted["collection"] = collection
            inserted["rows"] = rows

    monkeypatch.setattr(milvus, "get_milvus_client", lambda: FakeClient())
    hit = milvus.cache_lookup_scoped([0.1, 0.2], "scope-abc", threshold=0.9)
    assert hit and hit["answer"] == "答案"
    assert 'scope_hash == "scope-abc"' in searched["filter"]
    assert "expires_at >" in searched["filter"]

    milvus.cache_insert_scoped(
        "问题",
        "答案",
        [0.1, 0.2],
        scope_hash="scope-abc",
        sources_json="[]",
    )
    row = inserted["rows"][0]
    assert inserted["collection"] == milvus.CACHE_V2_COLLECTION
    assert row["scope_hash"] == "scope-abc"
    assert row["expires_at"] > int(time.time())


def test_index_search_uses_pymilvus3_search_params_keyword(monkeypatch):
    """pymilvus 3.x rejects the legacy ``param`` keyword; guard the gateway contract."""
    captured: dict = {}

    class FakeClient:
        def search(self, collection_name, **kwargs):
            captured.update(kwargs)
            return [[]]

    monkeypatch.setattr(milvus, "get_milvus_client", lambda: FakeClient())
    milvus.search_dense_index([0.1], version_ids=[1], kb_ids=[2], top_k=5)
    assert "search_params" in captured
    assert "param" not in captured
    assert captured["filter"] == "version_id in [1] and kb_id in [2]"

    milvus.search_sparse_index("退货", version_ids=[1], kb_ids=[2], top_k=5)
    assert "search_params" in captured
    assert "param" not in captured


def test_rerank_failure_degrades_to_lexical(monkeypatch):
    hit = _hit("a", "苹果支持七天无理由退货", 0.9)
    monkeypatch.setattr(rag_service, "embed_texts", lambda texts: [[0.1, 0.2] for _ in texts])
    monkeypatch.setattr(rag_service, "search_dense_index", lambda *args, **kwargs: [hit])
    monkeypatch.setattr(rag_service, "search_sparse_index", lambda *args, **kwargs: [])

    from app.services.rerank import RerankOutcome

    def degraded(*_args, **_kwargs):
        return RerankOutcome(
            status="fallback_lexical",
            ranked=[(0, hit["text"])],
            provider="lexical",
            error_code="provider_auth",
            degraded=True,
        )

    monkeypatch.setattr(rag_service, "rerank_with_status", degraded)
    result = rag_service.advanced_retrieve(
        "如何退货",
        {1: "售后.txt"},
        version_ids=[1],
        kb_ids=[1],
        top_k=4,
        rerank_top_n=2,
    )
    assert result.degraded is True
    assert result.trace["rerank_status"] == "fallback_lexical"
    assert result.trace["rerank_error"] == "provider_auth"
    assert result.warnings
    assert len(result.sources) == 1


@pytest.fixture()
def scope_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'scope.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        workspace = Workspace(name="Default", slug="default")
        reader = User(username="reader", password_hash="x", role="user")
        db.add_all([workspace, reader])
        db.commit()
        db.refresh(workspace)
        db.refresh(reader)
        kb1 = KnowledgeBase(workspace_id=workspace.id, name="One", slug="one")
        kb2 = KnowledgeBase(workspace_id=workspace.id, name="Two", slug="two")
        db.add_all([kb1, kb2])
        db.commit()
        db.refresh(kb1)
        db.refresh(kb2)
        db.add(KnowledgeBaseMember(kb_id=kb1.id, user_id=reader.id, permission="read"))
        doc1 = Document(
            filename="one.txt",
            file_type="txt",
            kb_id=kb1.id,
            workspace_id=workspace.id,
            status="ready",
            active_version_id=11,
        )
        doc2 = Document(
            filename="two.txt",
            file_type="txt",
            kb_id=kb2.id,
            workspace_id=workspace.id,
            status="ready",
            active_version_id=22,
        )
        db.add_all([doc1, doc2])
        db.commit()
        db.refresh(doc1)
        db.refresh(doc2)
        ids = {"reader": reader, "kb1": kb1.id, "kb2": kb2.id, "doc1": doc1.id, "doc2": doc2.id}
    yield factory, ids


def test_scope_only_includes_member_kb(scope_db):
    factory, ids = scope_db
    with factory() as db:
        reader = db.get(User, ids["reader"].id)
        scope = resolve_retrieval_scope(db, reader)
    assert scope.kb_ids == [ids["kb1"]]
    assert scope.version_ids == [11]
    assert scope.doc_ids == []
    assert scope.resolved_doc_ids == [ids["doc1"]]


def test_scope_rejects_foreign_kb_and_document(scope_db):
    factory, ids = scope_db
    with factory() as db:
        reader = db.get(User, ids["reader"].id)
        with pytest.raises(RetrievalScopeForbidden):
            resolve_retrieval_scope(db, reader, kb_ids=[ids["kb2"]])
        with pytest.raises(RetrievalScopeForbidden):
            resolve_retrieval_scope(db, reader, doc_ids=[ids["doc2"]])
        with pytest.raises(RetrievalScopeNotFound):
            resolve_retrieval_scope(db, reader, doc_ids=[9999])


def test_rerank_dashscope_401_normalizes_to_provider_http_error(monkeypatch):
    """DashScope 401 must surface as a normalized ProviderHTTPError, not an
    unhandled httpx.HTTPStatusError that would turn probe calls into a 500."""
    import app.services.rerank as rerank_mod
    from app.core.config import settings

    # Pin the DashScope rerank path; provider switching in other tests mutates
    # the shared settings object and would otherwise route to the local fallback.
    monkeypatch.setattr(settings, "rerank_provider", "dashscope", raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "test-key", raising=False)
    monkeypatch.setattr(settings, "dashscope_base_url", "https://dashscope.example", raising=False)

    def _fake_post(url, json, headers, timeout):
        req = httpx.Request("POST", url)
        resp = httpx.Response(401, text="unauthorized", request=req)
        return resp

    monkeypatch.setattr(rerank_mod.httpx, "post", _fake_post)
    with pytest.raises(ProviderHTTPError) as exc:
        rerank("问题", ["文本一", "文本二"], top_n=2)
    assert exc.value.status_code == 401
