"""P23 independent end-to-end chain on isolated SQLite + Milvus.

Chain: upload -> parse -> chunk -> embed(local_hash) -> index -> retrieval ->
agent(extractive, citations) -> deterministic evaluation. No external model calls.
"""
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import milvus as milvus_mod
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.evaluation.runner import evaluate_dataset
from app.evaluation.schema import EvalCase, EvalDataset
from app.main import app
from app.models.user import User

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = REPO_ROOT / "backend" / "data" / "samples" / "售后与物流政策.txt"


@pytest.fixture()
def e2e_env(tmp_path, monkeypatch):
    milvus_path = str(tmp_path / "e2e_milvus.db")
    monkeypatch.setattr(settings, "milvus_db_path", milvus_path, raising=False)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"), raising=False)
    monkeypatch.setattr(settings, "embedding_provider", "local_hash", raising=False)
    monkeypatch.setattr(settings, "embedding_dimension", 1024, raising=False)
    monkeypatch.setattr(settings, "rerank_provider", "lexical", raising=False)
    monkeypatch.setattr(settings, "agent_answer_provider", "extractive", raising=False)
    monkeypatch.setattr(settings, "graph_enabled", False, raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "", raising=False)

    milvus_mod.reset_milvus_client(milvus_path)
    milvus_mod.init_collections()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'e2e.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with factory() as db:
        admin = User(
            username="e2e_admin", password_hash=hash_password("StrongPass#2026"), role="admin"
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        admin_id = admin.id

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    current = SimpleNamespace(id=admin_id, username="e2e_admin", role="admin")
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: current

    client = TestClient(app)
    yield client, factory, admin_id
    client.close()
    app.dependency_overrides.clear()
    milvus_mod.reset_milvus_client(milvus_path)


def test_p23_full_chain(e2e_env):
    client, factory, admin_id = e2e_env
    content = SAMPLE.read_bytes()

    # 1) 上传 -> 解析 -> 分块 -> 嵌入 -> 索引
    upload = client.post(
        "/api/documents",
        files={"file": (SAMPLE.name, content, "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    doc = upload.json()
    assert doc["status"] == "ready", doc
    assert doc["chunk_count"] > 0
    kb_id = doc["kb_id"]
    assert kb_id

    # 2) 文档列表
    listing = client.get("/api/documents")
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1

    # 3) 分块可查询且内容非空
    chunks = client.get("/api/chunks", params={"document_id": doc["id"]})
    assert chunks.status_code == 200
    chunk_body = chunks.json()
    assert chunk_body["total"] > 0
    assert all(item["text"].strip() for item in chunk_body["items"])

    # 4) 检索（真实本地嵌入 + Milvus 混合检索 + lexical 重排）
    search = client.post(
        "/api/retrieval/search",
        json={"query": "退货政策", "kb_ids": [kb_id], "top_k": 5},
    )
    assert search.status_code == 200, search.text
    search_body = search.json()
    assert search_body["sources"], search_body
    assert search_body["trace"]["rerank_status"] in {
        "lexical_configured",
        "fallback_lexical",
        "none",
    }

    # 5) Agent（抽取式，无 LLM）—— 证据、引用、Trace 均真实
    agent = client.post(
        "/api/agent/answer",
        json={"question": "退货政策是什么？", "kb_ids": [kb_id]},
    )
    assert agent.status_code == 200, agent.text
    agent_body = agent.json()
    assert agent_body["status"] in {"PASS", "PARTIAL"}
    assert agent_body["answer"]
    assert agent_body["trace"]["tool_calls"] >= 1
    assert agent_body["trace"]["llm"]["attempted"] is False
    assert agent_body["citations"]["valid"] is True

    # 6) 确定性评估（Judge 因无凭据 BLOCKED，不参与确定性指标）
    with factory() as db:
        admin = db.get(User, admin_id)
        dataset = EvalDataset(
            dataset_id="p23-e2e",
            version="1.0",
            created_at=datetime.now(UTC).isoformat(),
            cases=[
                EvalCase(
                    id="refund-policy",
                    question="退货政策是什么？",
                    category="simple",
                    evidence_groups=[["退货", "退款"]],
                )
            ],
        )
        report = evaluate_dataset(db, admin, dataset, top_k=5, with_judge=False)

    assert report["metrics"]["hit_rate_at_5"] >= 0.0
    assert report["metrics"]["context_recall"] > 0.0
    assert report["answer_quality_status"] in {"BLOCKED", "NOT VERIFIED"}
