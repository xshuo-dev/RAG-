"""API/SSE 契约测试：受控 provider，不调用真实模型。"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import chat as chat_module
from app.api import retrieval as retrieval_module
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.document import Document
from app.models.knowledge import DocumentVersion, KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User
from app.schemas.chat import SourceOut
from app.services.provider_errors import ProviderHTTPError, ProviderStreamError
from app.services.query_understanding import analyze_query
from app.services.rag_service import AdvancedRetrieval


@pytest.fixture()
def api_env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        user = User(username="tester", password_hash=hash_password("StrongPass#2026"), role="admin")
        reader = User(username="reader", password_hash=hash_password("ReaderPass#2026"), role="user")
        db.add_all([user, reader])
        db.commit()
        db.refresh(user)
        db.refresh(reader)

        workspace = Workspace(name="Default", slug="default")
        db.add(workspace)
        db.commit()
        db.refresh(workspace)

        kb1 = KnowledgeBase(workspace_id=workspace.id, name="KB One", slug="kb-one")
        kb2 = KnowledgeBase(workspace_id=workspace.id, name="KB Two", slug="kb-two")
        db.add_all([kb1, kb2])
        db.commit()
        db.refresh(kb1)
        db.refresh(kb2)

        db.add(KnowledgeBaseMember(kb_id=kb1.id, user_id=reader.id, permission="read"))
        document = Document(
            filename="sample.txt",
            file_type="txt",
            size=10,
            chunk_count=1,
            status="ready",
            workspace_id=workspace.id,
            kb_id=kb1.id,
            active_version_id=None,
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        version = DocumentVersion(
            document_id=document.id,
            version_number=1,
            content_sha256="0" * 64,
            filename="sample.txt",
            mime_type="text/plain",
            size=10,
            status="ready",
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        document.active_version_id = version.id
        db.commit()

        ids = SimpleNamespace(
            user_id=user.id,
            reader_id=reader.id,
            kb1=kb1.id,
            kb2=kb2.id,
            doc_id=document.id,
            version_id=version.id,
        )

    test_user = SimpleNamespace(id=ids.user_id, username="tester", role="admin")
    reader_user = SimpleNamespace(id=ids.reader_id, username="reader", role="user")
    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(chat_module, "SessionLocal", factory)
    yield TestClient(app), factory, test_user, reader_user, ids
    app.dependency_overrides.clear()


def _retrieval(source: SourceOut) -> AdvancedRetrieval:
    return AdvancedRetrieval(
        sources=[source],
        context="[1] 七天无理由退货",
        analysis=analyze_query("可以退货吗？"),
        trace={"dense_hits": 1, "sparse_hits": 1, "selected": 1, "rerank_status": "lexical_configured"},
        degraded=False,
        warnings=[],
    )


@pytest.mark.contract
def test_health_contract(api_env):
    client, _, _, _, _ = api_env
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "rag-studio"
    assert "providers" not in body
    assert "environment" not in body


@pytest.mark.contract
def test_auth_register_login_and_unauthorized(api_env):
    client, _, _, _, _ = api_env
    assert client.get("/api/conversations").status_code == 401

    registered = client.post("/api/auth/register", json={"username": "alice", "password": "AlicePass#2026"})
    assert registered.status_code == 201

    login = client.post("/api/auth/login", json={"username": "alice", "password": "AlicePass#2026"})
    assert login.status_code == 200
    assert login.json()["access_token"]

    duplicate = client.post("/api/auth/register", json={"username": "alice", "password": "AlicePass#2026"})
    assert duplicate.status_code == 409


@pytest.mark.contract
def test_explicit_conversation_creation(api_env):
    client, factory, test_user, _, _ = api_env
    assert client.post("/api/conversations", json={}).status_code == 401

    app.dependency_overrides[get_current_user] = lambda: test_user
    created = client.post("/api/conversations", json={})
    assert created.status_code == 201
    body = created.json()
    assert body["title"] == "新对话"
    assert body["id"] > 0

    listing = client.get("/api/conversations")
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [body["id"]]

    from app.models.chat import Conversation

    with factory() as db:
        row = db.get(Conversation, body["id"])
        assert row is not None
        assert row.user_id == test_user.id


@pytest.mark.contract
def test_first_message_names_empty_conversation(api_env, monkeypatch):
    client, factory, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    created = client.post("/api/conversations", json={}).json()

    source = SourceOut(
        doc_id=ids.doc_id,
        filename="sample.txt",
        text="七天无理由退货",
        score=0.9,
        chunk_id="chunk-1",
        version_id=ids.version_id,
    )
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1, 0.2])
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)
    monkeypatch.setattr(chat_module, "run_scoped_retrieval", lambda *_, **__: _retrieval(source))
    monkeypatch.setattr(chat_module, "stream_chat", lambda _messages, **_: iter(["ok [1]"]))
    monkeypatch.setattr(chat_module, "recommend_questions_scoped", lambda *_: [])
    monkeypatch.setattr(chat_module, "cache_insert_scoped", lambda *_, **__: None)

    response = client.post(
        "/api/chat",
        json={"question": "退货政策是什么？", "conversation_id": created["id"]},
    )
    assert response.status_code == 200

    from app.models.chat import Conversation

    with factory() as db:
        row = db.get(Conversation, created["id"])
        assert row is not None
        assert row.title == "退货政策是什么？"


@pytest.mark.contract
def test_sse_sources_trace_citations_done(api_env, monkeypatch):
    client, _, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    source = SourceOut(
        doc_id=ids.doc_id,
        filename="sample.txt",
        text="七天无理由退货",
        score=0.9,
        chunk_id="chunk-1",
        version_id=ids.version_id,
    )
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1, 0.2])
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)
    monkeypatch.setattr(chat_module, "run_scoped_retrieval", lambda *_, **__: _retrieval(source))
    monkeypatch.setattr(chat_module, "stream_chat", lambda _messages, **_: iter(["支持", "七天无理由退货 [1]"]))
    monkeypatch.setattr(chat_module, "recommend_questions_scoped", lambda *_: [])
    monkeypatch.setattr(chat_module, "cache_insert_scoped", lambda *_, **__: None)

    response = client.post("/api/chat", json={"question": "可以退货吗？"})
    assert response.status_code == 200
    text = response.text
    for event_type in ("sources", "trace", "delta", "citations", "done"):
        assert f'"type": "{event_type}"' in text
    assert text.index('"type": "sources"') < text.index('"type": "trace"')
    assert text.index('"type": "trace"') < text.index('"type": "delta"')
    assert text.index('"type": "citations"') < text.index('"type": "done"')
    assert f'"version_id": {ids.version_id}' in text
    assert '"citation_valid": true' in text
    assert '"evidence": true' in text


@pytest.mark.contract
def test_sse_retrieval_error_is_explicit(api_env, monkeypatch):
    client, _, test_user, _, _ = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1])
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)

    def fail(*_args, **_kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(chat_module, "run_scoped_retrieval", fail)
    response = client.post("/api/chat", json={"question": "test"})
    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert "retrieval_error" in response.text
    assert "traceback" not in response.text.lower()


@pytest.mark.contract
def test_sse_no_evidence_skips_llm(api_env, monkeypatch):
    client, _, test_user, _, _ = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1])
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)
    monkeypatch.setattr(
        chat_module,
        "run_scoped_retrieval",
        lambda *_, **__: AdvancedRetrieval(
            sources=[],
            context="",
            analysis=analyze_query("不存在"),
            trace={"selected": 0},
        ),
    )
    called = {"llm": False}

    def _stream(_messages, **_):
        called["llm"] = True
        return iter(["不应调用"])

    monkeypatch.setattr(chat_module, "stream_chat", _stream)
    response = client.post("/api/chat", json={"question": "不存在的信息"})
    assert response.status_code == 200
    assert "知识库中暂无相关信息" in response.text
    assert '"evidence": false' in response.text
    assert called["llm"] is False


@pytest.mark.contract
def test_chat_rejects_out_of_scope_kb(api_env):
    client, _, _, reader_user, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: reader_user
    response = client.post("/api/chat", json={"question": "退货政策", "kb_ids": [ids.kb2]})
    assert response.status_code == 403


@pytest.mark.contract
def test_retrieval_search_endpoint(api_env, monkeypatch):
    client, _, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    source = SourceOut(
        doc_id=ids.doc_id,
        filename="sample.txt",
        text="七天无理由退货",
        score=0.8,
        chunk_id="chunk-1",
        version_id=ids.version_id,
    )
    monkeypatch.setattr(retrieval_module, "run_scoped_retrieval", lambda *_, **__: _retrieval(source))
    response = client.post("/api/retrieval/search", json={"query": "可以退货吗"})
    assert response.status_code == 200
    body = response.json()
    assert body["sources"][0]["chunk_id"] == "chunk-1"
    assert body["trace"]["scope"]["version_ids"] == [ids.version_id]
    assert body["degraded"] is False


@pytest.mark.contract
def test_document_analyze_endpoint(api_env):
    client, _, test_user, _, _ = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    html = b"<html><head><title>FAQ</title></head><body><h1>Shipping</h1><p>Free shipping.</p></body></html>"
    response = client.post(
        "/api/documents/analyze",
        files={"file": ("faq.html", html, "text/html")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["parser"] == "stdlib_html"
    assert body["metadata"]["title"] == "FAQ"
    assert body["ocr_required"] is False

    bad = client.post(
        "/api/documents/analyze",
        files={"file": ("fake.pdf", b"not-pdf", "application/pdf")},
    )
    assert bad.status_code == 400


@pytest.mark.contract
def _patch_retrieval_ok(monkeypatch, ids, user, chat_module):
    source = SourceOut(
        doc_id=ids.doc_id,
        filename="sample.txt",
        text="七天无理由退货",
        score=0.9,
        chunk_id="chunk-1",
        version_id=ids.version_id,
    )
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1, 0.2])
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)
    monkeypatch.setattr(chat_module, "run_scoped_retrieval", lambda *_, **__: _retrieval(source))
    monkeypatch.setattr(chat_module, "recommend_questions_scoped", lambda *_: [])
    monkeypatch.setattr(chat_module, "cache_insert_scoped", lambda *_, **__: None)


@pytest.mark.contract
def test_sse_error_payload_is_structured_object(api_env, monkeypatch):
    """SSE error 载荷必须是结构化对象，含 code/message/category/status。"""
    client, _, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    _patch_retrieval_ok(monkeypatch, ids, test_user, chat_module)

    def fail_llm(_messages, **_):
        raise ProviderHTTPError(401, "provider_auth")

    monkeypatch.setattr(chat_module, "stream_chat", fail_llm)
    response = client.post("/api/chat", json={"question": "可以退货吗？"})
    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert '"code": "provider_auth"' in response.text
    assert '"category": "auth"' in response.text
    assert '"message"' in response.text
    assert "traceback" not in response.text.lower()
    # 不应把失败伪装成成功回答（无 done 事件）
    assert '"type": "done"' not in response.text


@pytest.mark.contract
def test_sse_error_rate_limited_classified(api_env, monkeypatch):
    client, _, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    _patch_retrieval_ok(monkeypatch, ids, test_user, chat_module)

    def fail_llm(_messages, **_):
        raise ProviderHTTPError(429, "provider_rate_limited")

    monkeypatch.setattr(chat_module, "stream_chat", fail_llm)
    response = client.post("/api/chat", json={"question": "test"})
    assert '"code": "provider_rate_limited"' in response.text
    assert '"category": "rate_limit"' in response.text


@pytest.mark.contract
def test_sse_error_stream_interrupted_classified(api_env, monkeypatch):
    client, _, test_user, _, ids = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    _patch_retrieval_ok(monkeypatch, ids, test_user, chat_module)

    def fail_llm(_messages, **_):
        raise ProviderStreamError("模型服务连接中断")

    monkeypatch.setattr(chat_module, "stream_chat", fail_llm)
    response = client.post("/api/chat", json={"question": "test"})
    assert '"code": "stream_interrupted"' in response.text
    assert '"category": "stream"' in response.text


@pytest.mark.contract
def test_sse_embedding_auth_error_classified(api_env, monkeypatch):
    client, _, test_user, _, _ = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    monkeypatch.setattr(chat_module, "cache_lookup_scoped", lambda *_: None)

    def fail_embed(_q):
        raise ProviderHTTPError(401, "provider_auth")

    monkeypatch.setattr(chat_module, "embed_query", fail_embed)
    response = client.post("/api/chat", json={"question": "test"})
    assert response.status_code == 200
    assert '"code": "provider_auth"' in response.text
    assert '"status": "BLOCKED"' in response.text

