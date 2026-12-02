"""分块查询必须按用户可访问知识库收敛，禁止跨库读取。"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.document import Document
from app.models.knowledge import (
    ChunkRecord,
    DocumentVersion,
    KnowledgeBase,
    KnowledgeBaseMember,
    Workspace,
)
from app.models.user import User
from app.services.knowledge_service import list_chunks


@pytest.fixture()
def chunk_env(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'chunks.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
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

        reader = User(username="reader", password_hash="x" * 60, role="user")
        admin = User(username="admin", password_hash="x" * 60, role="admin")
        db.add_all([reader, admin])
        db.commit()
        db.refresh(reader)
        db.refresh(admin)

        db.add(KnowledgeBaseMember(kb_id=kb1.id, user_id=reader.id, permission="read"))

        doc1 = Document(
            filename="one.txt", file_type="txt", workspace_id=workspace.id, kb_id=kb1.id
        )
        doc2 = Document(
            filename="two.txt", file_type="txt", workspace_id=workspace.id, kb_id=kb2.id
        )
        db.add_all([doc1, doc2])
        db.commit()
        db.refresh(doc1)
        db.refresh(doc2)

        version1 = DocumentVersion(
            document_id=doc1.id, version_number=1, content_sha256="a" * 64, filename="one.txt"
        )
        version2 = DocumentVersion(
            document_id=doc2.id, version_number=1, content_sha256="b" * 64, filename="two.txt"
        )
        db.add_all([version1, version2])
        db.commit()
        db.refresh(version1)
        db.refresh(version2)

        db.add_all(
            [
                ChunkRecord(
                    chunk_id="c1",
                    document_version_id=version1.id,
                    doc_id=doc1.id,
                    kb_id=kb1.id,
                    workspace_id=workspace.id,
                    ordinal=0,
                    text="visible",
                    content_hash="1" * 64,
                    active=True,
                ),
                ChunkRecord(
                    chunk_id="c2",
                    document_version_id=version2.id,
                    doc_id=doc2.id,
                    kb_id=kb2.id,
                    workspace_id=workspace.id,
                    ordinal=0,
                    text="secret",
                    content_hash="2" * 64,
                    active=True,
                ),
            ]
        )
        db.commit()
        ids = SimpleNamespace(
            reader=reader.id,
            admin=admin.id,
            kb1=kb1.id,
            kb2=kb2.id,
            doc1=doc1.id,
            doc2=doc2.id,
        )

    with factory() as db:
        yield db, ids


def test_list_chunks_only_returns_accessible_knowledge_bases(chunk_env):
    db, ids = chunk_env
    reader = db.get(User, ids.reader)
    total, rows = list_chunks(db, reader)
    assert total == 1
    assert [row.chunk_id for row in rows] == ["c1"]


def test_list_chunks_rejects_foreign_document(chunk_env):
    db, ids = chunk_env
    reader = db.get(User, ids.reader)
    with pytest.raises(HTTPException) as exc:
        list_chunks(db, reader, document_id=ids.doc2)
    assert exc.value.status_code == 403


def test_admin_can_see_all_chunks(chunk_env):
    db, ids = chunk_env
    admin = db.get(User, ids.admin)
    total, rows = list_chunks(db, admin)
    assert total == 2
    assert {row.chunk_id for row in rows} == {"c1", "c2"}
