"""P16 Embedding 向量版本隔离与迁移测试。

使用本地 Milvus Lite + 临时 SQLite 隔离环境，覆盖：
- profile -> 物理集合名映射与隔离
- active_collection 随 profile 切换
- 迁移计划构造
- 迁移在无真实凭据时安全回滚，源集合数据保持完整
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.config import settings
from app.core.database import Base
from app.core.milvus import (
    active_collection,
    insert_index_chunks,
    profile_collection_name,
    query_index_chunks,
)
from app.models.user import User
from app.services.embedding import embed_texts
from app.services.embedding_migration import plan_migration, run_migration


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    """把 Milvus / 上传 / SQLite 全部指向临时路径，隔离真实数据。"""
    monkeypatch.setattr(settings, "milvus_db_path", str(tmp_path / "milvus.db"))
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "app.db"))
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    from app.core import milvus as milvus_mod

    milvus_mod._milvus_client_for.cache_clear()
    milvus_mod.init_collections()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'app.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    yield session, milvus_mod
    session.close()
    engine.dispose()
    milvus_mod._milvus_client_for.cache_clear()


def test_profile_collection_isolation():
    """不同 profile 映射到不同物理集合，默认本地 profile 复用既有集合。"""
    local = profile_collection_name("local_hash:v1:1024")
    cloud = profile_collection_name("dashscope:text-embedding-v4:1024:v1")
    assert local == settings.index_collection
    assert cloud != local
    assert cloud.startswith(settings.index_collection)


def test_active_collection_follows_provider(monkeypatch):
    """切换 provider 后，当前生效集合随之改变。"""
    monkeypatch.setattr(settings, "embedding_provider", "local_hash")
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-v4")
    monkeypatch.setattr(settings, "embedding_dimension", 1024)
    assert active_collection() == settings.index_collection
    monkeypatch.setattr(settings, "embedding_provider", "dashscope")
    assert active_collection() != settings.index_collection
    assert "dashscope" in active_collection()


def test_plan_migration_source_target():
    plan = plan_migration("dashscope", "text-embedding-v4")
    assert plan.source_profile == "local_hash:v1:1024"
    assert plan.target_profile == "dashscope:text-embedding-v4:1024:v1"
    assert plan.source_collection == settings.index_collection
    assert plan.target_collection != plan.source_collection


def test_run_migration_blocked_without_credentials(isolated_env, monkeypatch):
    """无有效凭据时真实嵌入调用被 BLOCKED，回滚后源集合数据保持完整。"""
    db, milvus_mod = isolated_env
    monkeypatch.setattr(settings, "embedding_provider", "local_hash")
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-v4")
    monkeypatch.setattr(settings, "dashscope_api_key", "invalid-key-for-test")

    # 在源集合写入一条本地向量，验证迁移不破坏源数据
    rows = [
        {
            "chunk_id": "c1",
            "doc_id": 1,
            "version_id": 1,
            "kb_id": 1,
            "workspace_id": 1,
            "text": "七天无理由退货",
            "page": 1,
            "section": "售后",
            "kind": "paragraph",
            "content_hash": "h1",
        }
    ]
    vectors = embed_texts([row["text"] for row in rows])
    insert_index_chunks(rows, vectors, collection=active_collection())

    admin = User(username="admin", role="admin", password_hash="x" * 40)
    db.add(admin)
    db.commit()
    db.refresh(admin)

    plan = run_migration(
        db,
        admin,
        target_provider="dashscope",
        target_model="text-embedding-v4",
        backup_name="p16-test-backup",
    )
    assert plan.status in ("BLOCKED", "FAIL")
    assert plan.backup_id is not None
    # 回滚后 provider 恢复为 local_hash，源集合数据仍在
    assert settings.embedding_provider == "local_hash"
    source_rows = query_index_chunks([1], collection=plan.source_collection)
    assert len(source_rows) == 1
