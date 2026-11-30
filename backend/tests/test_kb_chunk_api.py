"""R3 知识库 / 分块 / 文档处理接口契约测试（受控数据，不调用真实模型）。"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.document import Document
from app.models.knowledge import ChunkRecord, DocumentVersion, KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User


@pytest.fixture()
def kb_env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'kb.db'}", connect_args={"check_same_thread": False})

    # Match production, which enforces SQLite foreign keys.
    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        admin = User(username="adm", password_hash=hash_password("AdmPass#2026"), role="admin")
        member = User(username="mem", password_hash=hash_password("MemPass#2026"), role="user")
        stranger = User(username="out", password_hash=hash_password("OutPass#2026"), role="user")
        db.add_all([admin, member, stranger])
        db.commit()
        db.refresh(admin)
        db.refresh(member)
        db.refresh(stranger)

        ws = Workspace(name="W", slug="w")
        db.add(ws)
        db.commit()
        db.refresh(ws)

        kb = KnowledgeBase(workspace_id=ws.id, name="商品库", slug="goods")
        db.add(kb)
        db.commit()
        db.refresh(kb)

        kb2 = KnowledgeBase(workspace_id=ws.id, name="私密库", slug="private")
        db.add(kb2)
        db.commit()
        db.refresh(kb2)

        db.add(KnowledgeBaseMember(kb_id=kb.id, user_id=member.id, permission="admin"))

        document = Document(
            filename="policy.txt",
            file_type="txt",
            size=10,
            chunk_count=1,
            status="ready",
            workspace_id=ws.id,
            kb_id=kb.id,
            active_version_id=None,
        )
        db.add(document)
        db.commit()
        db.refresh(document)

        version = DocumentVersion(
            document_id=document.id,
            version_number=1,
            content_sha256="0" * 64,
            filename="policy.txt",
            mime_type="text/plain",
            size=10,
            status="ready",
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        document.active_version_id = version.id
        db.commit()

        chunk = ChunkRecord(
            chunk_id="chunk-abc",
            document_version_id=version.id,
            doc_id=document.id,
            kb_id=kb.id,
            workspace_id=ws.id,
            ordinal=0,
            text="七天无理由退货",
            char_count=7,
            page=1,
            section="售后",
            kind="paragraph",
            content_hash="h",
            active=True,
        )
        db.add(chunk)
        db.commit()

    admin_ns = SimpleNamespace(id=admin.id, username="adm", role="admin")
    member_ns = SimpleNamespace(id=member.id, username="mem", role="user")
    stranger_ns = SimpleNamespace(id=stranger.id, username="out", role="user")
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    def set_user(ns):
        app.dependency_overrides[get_current_user] = lambda: ns

    yield client, set_user, admin_ns, member_ns, stranger_ns
    app.dependency_overrides.clear()


@pytest.mark.contract
def test_kb_crud_lifecycle(kb_env):
    client, set_user, admin, member, _ = kb_env
    set_user(admin)

    created = client.post("/api/knowledge-bases", json={"name": "新建库", "slug": "new-kb"})
    assert created.status_code == 201, created.text
    kb_id = created.json()["id"]

    listed = client.get("/api/knowledge-bases")
    assert listed.status_code == 200
    assert any(k["id"] == kb_id for k in listed.json()["items"])

    detail = client.get(f"/api/knowledge-bases/{kb_id}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "新建库"

    updated = client.put(f"/api/knowledge-bases/{kb_id}", json={"name": "改名库"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "改名库"

    stats = client.get(f"/api/knowledge-bases/{kb_id}/stats")
    assert stats.status_code == 200
    assert stats.json()["document_count"] == 0

    deleted = client.delete(f"/api/knowledge-bases/{kb_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/knowledge-bases/{kb_id}").status_code == 404


@pytest.mark.contract
def test_kb_duplicate_name_returns_conflict(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    # slug 唯一性按工作区隔离：在同一工作区内重复 slug 才冲突
    existing = next(
        k for k in client.get("/api/knowledge-bases").json()["items"] if k["slug"] == "goods"
    )
    dup = client.post(
        "/api/knowledge-bases",
        json={"name": "商品库", "slug": "goods", "workspace_id": existing["workspace_id"]},
    )
    assert dup.status_code == 409


@pytest.mark.contract
def test_kb_delete_with_documents_blocked(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    # 默认知识库含一个文档，删除应被拒绝
    listed = client.get("/api/knowledge-bases").json()["items"]
    kb_with_doc = next(k for k in listed if k["document_count"] > 0)
    resp = client.delete(f"/api/knowledge-bases/{kb_with_doc['id']}")
    assert resp.status_code == 409
    assert "document" in resp.json()["detail"]["code"]


@pytest.mark.contract
def test_kb_delete_empty_removes_members(kb_env):
    client, set_user, admin, member, _ = kb_env
    set_user(admin)
    # 新建空知识库（创建时自动写入成员授权），删除应成功且不触发外键约束失败。
    created = client.post("/api/knowledge-bases", json={"name": "待删库", "slug": "to-delete"})
    assert created.status_code == 201, created.text
    kb_id = created.json()["id"]

    resp = client.delete(f"/api/knowledge-bases/{kb_id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["message"]

    assert client.get(f"/api/knowledge-bases/{kb_id}").status_code == 404


@pytest.mark.contract
def test_kb_member_scope_isolation(kb_env):
    client, set_user, admin, member, stranger = kb_env
    set_user(member)
    # member 可访问被授权的知识库
    listed = client.get("/api/knowledge-bases").json()["items"]
    assert all(k["slug"] in ("goods",) for k in listed)

    # stranger 无任何授权，列表为空且访问详情被拒
    set_user(stranger)
    assert client.get("/api/knowledge-bases").json()["total"] == 0
    # 直接访问未授权知识库
    resp = client.get("/api/knowledge-bases/1")
    assert resp.status_code == 403


@pytest.mark.contract
def test_chunk_list_and_detail(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    listed = client.get("/api/chunks")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] >= 1
    chunk = body["items"][0]
    assert chunk["chunk_id"] == "chunk-abc"
    assert "text" in chunk

    detail = client.get("/api/chunks/chunk-abc")
    assert detail.status_code == 200
    assert detail.json()["text"] == "七年无理由退货" or detail.json()["text"] == "七天无理由退货"

    meta = client.get("/api/chunks/chunk-abc/metadata")
    assert meta.status_code == 200
    assert meta.json()["ordinal"] == 0


@pytest.mark.contract
def test_chunk_missing_returns_404(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    assert client.get("/api/chunks/nope").status_code == 404


@pytest.mark.contract
def test_kb_documents_and_index_status(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    items = client.get("/api/knowledge-bases").json()["items"]
    kb_id = next(k["id"] for k in items if k["document_count"] > 0)
    docs = client.get(f"/api/knowledge-bases/{kb_id}/documents")
    assert docs.status_code == 200
    assert docs.json()["total"] >= 1

    idx = client.get(f"/api/knowledge-bases/{kb_id}/index-status")
    assert idx.status_code == 200
    assert "status" in idx.json()


@pytest.mark.contract
def test_document_processing_status(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    doc_id = client.get("/api/knowledge-bases/1/documents").json()["items"][0]["id"]
    resp = client.get(f"/api/documents/{doc_id}/processing")
    assert resp.status_code == 200
    body = resp.json()
    assert body["document_id"] == doc_id
    assert body["chunk_count"] == 1
    assert body["status"] == "ready"


@pytest.mark.contract
def test_document_processing_missing_404(kb_env):
    client, set_user, admin, _, _ = kb_env
    set_user(admin)
    assert client.get("/api/documents/9999/processing").status_code == 404
