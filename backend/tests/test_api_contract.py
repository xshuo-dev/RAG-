"""API/SSE 契约测试：受控 provider，不调用真实模型。"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import chat as chat_module
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.user import User
from app.schemas.chat import SourceOut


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
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id

    test_user = SimpleNamespace(id=user_id, username="tester", role="admin")
    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(chat_module, "SessionLocal", factory)
    yield TestClient(app), factory, test_user
    app.dependency_overrides.clear()


@pytest.mark.contract
def test_health_contract(api_env):
    client, _, _ = api_env
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "providers" in body


@pytest.mark.contract
def test_auth_register_login_and_unauthorized(api_env):
    client, _, _ = api_env
    assert client.get("/api/conversations").status_code == 401

    registered = client.post("/api/auth/register", json={"username": "alice", "password": "AlicePass#2026"})
    assert registered.status_code == 201

    login = client.post("/api/auth/login", json={"username": "alice", "password": "AlicePass#2026"})
    assert login.status_code == 200
    assert login.json()["access_token"]

    duplicate = client.post("/api/auth/register", json={"username": "alice", "password": "AlicePass#2026"})
    assert duplicate.status_code == 409


@pytest.mark.contract
def test_sse_sources_delta_done(api_env, monkeypatch):
    client, _, test_user = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    source = SourceOut(doc_id=1, filename="sample.txt", text="七天无理由退货", score=0.9)
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1, 0.2])
    monkeypatch.setattr(chat_module, "cache_lookup", lambda _: None)
    monkeypatch.setattr(chat_module, "retrieve", lambda *_: ([source], "[1] 七天无理由退货"))
    monkeypatch.setattr(chat_module, "stream_chat", lambda _: iter(["支持", "七天无理由退货"]))
    monkeypatch.setattr(chat_module, "recommend_questions", lambda _: [])
    monkeypatch.setattr(chat_module, "cache_insert", lambda *_: None)

    response = client.post("/api/chat", json={"question": "可以退货吗？"})
    assert response.status_code == 200
    text = response.text
    assert '"type": "sources"' in text
    assert '"type": "delta"' in text
    assert '"type": "done"' in text
    assert text.index('"type": "sources"') < text.index('"type": "delta"') < text.index('"type": "done"')


@pytest.mark.contract
def test_sse_retrieval_error_is_explicit(api_env, monkeypatch):
    client, _, test_user = api_env
    app.dependency_overrides[get_current_user] = lambda: test_user
    monkeypatch.setattr(chat_module, "embed_query", lambda _: [0.1])
    monkeypatch.setattr(chat_module, "cache_lookup", lambda _: None)

    def fail(*_):
        raise RuntimeError("provider down")

    monkeypatch.setattr(chat_module, "retrieve", fail)
    response = client.post("/api/chat", json={"question": "test"})
    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert "traceback" not in response.text.lower()


@pytest.mark.contract
def test_document_analyze_endpoint(api_env):
    client, _, test_user = api_env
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
