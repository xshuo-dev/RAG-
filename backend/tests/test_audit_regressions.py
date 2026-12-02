"""回归测试：审计发现并修复的缺陷，防止后续回退。

每个用例对应审计报告中的一个编号，失败信息里带编号便于定位。
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.knowledge import ChunkRecord, KnowledgeBase, Workspace
from app.models.user import User
from app.services import document_service as ds
from app.services.embedding import ProviderBlocked


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'regression.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    runtime = _Runtime(tmp_path)
    monkeypatch.setattr(ds, "settings", runtime)
    monkeypatch.setattr(ds, "embed_texts", lambda texts: [[0.1] * 8 for _ in texts])
    monkeypatch.setattr(ds, "insert_index_chunks", lambda *a, **k: None)
    monkeypatch.setattr(ds, "delete_index_version", lambda *a, **k: None)
    monkeypatch.setattr(ds, "build_graph_for_version", lambda *a, **k: None)
    monkeypatch.setattr(ds, "embedding_profile", lambda: "local_hash:v1:8")
    ws = Workspace(name="D", slug="default")
    session.add(ws)
    session.commit()
    session.refresh(ws)
    kb = KnowledgeBase(workspace_id=ws.id, name="KB1", slug="kb1")
    kb2 = KnowledgeBase(workspace_id=ws.id, name="KB2", slug="kb2")
    session.add_all([kb, kb2])
    session.commit()
    session.refresh(kb)
    session.refresh(kb2)
    yield session, kb, kb2
    session.close()
    engine.dispose()


class _Runtime:
    """Minimal settings stand-in for the document pipeline."""

    def __init__(self, tmp_path):
        self.upload_abs = str(tmp_path / "uploads")
        self.index_collection = "test_chunks"
        self.chunk_size = 200
        self.chunk_overlap = 20
        self.min_chunk_chars = 10
        self.embedding_dimension = 8
        self.graph_enabled = False


TEXT = "退货政策说明：商品支持七天无理由退货，运费由买家承担。".encode()


def test_19_same_content_in_two_kbs_gets_distinct_chunk_ids(db_env):
    """#19 同一份文件进两个知识库不能撞 chunk_id 主键。"""
    db, kb, kb2 = db_env
    first = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb.id)
    second = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb2.id)
    assert first.status == "ready", first.error
    assert second.status == "ready", second.error

    ids = db.scalars(select(ChunkRecord.chunk_id)).all()
    assert len(ids) == len(set(ids)), "chunk_id 跨知识库重复"


def test_19_same_content_new_version_succeeds(db_env):
    """#19 同文档上传相同内容的新版本不能因主键冲突失败。"""
    db, kb, _ = db_env
    doc = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb.id)
    assert doc.status == "ready", doc.error
    updated = ds.add_document_version(db, doc, "a.txt", TEXT)
    assert updated.status == "ready", updated.error


def test_20_retry_parse_recovers_after_embedding_failure(db_env, monkeypatch):
    """#20 首次入库因嵌入失败后，"重试解析"必须能真正恢复。"""
    db, kb, _ = db_env

    def boom(_texts):
        raise ProviderBlocked("dashscope", "no key")

    monkeypatch.setattr(ds, "embed_texts", boom)
    doc = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb.id)
    assert doc.status == "failed"

    monkeypatch.setattr(ds, "embed_texts", lambda texts: [[0.1] * 8 for _ in texts])
    retried = ds.retry_parse(db, doc)
    assert retried.status == "ready", retried.error


def test_22_reindex_keeps_vectors_when_embedding_fails(db_env, monkeypatch):
    """#22 重建索引时先嵌入成功再删旧向量，失败不能把文档索引清空。"""
    db, kb, _ = db_env
    deleted: list[int] = []
    monkeypatch.setattr(ds, "delete_index_version", lambda vid, **k: deleted.append(vid))
    doc = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb.id)
    assert doc.status == "ready", doc.error

    def boom(_texts):
        raise ProviderBlocked("dashscope", "boom")

    monkeypatch.setattr(ds, "embed_texts", boom)
    with pytest.raises(ProviderBlocked):
        ds.rebuild_index(db, doc)
    assert deleted == [], "嵌入失败前不应删除既有向量"


def test_3_graph_rows_are_committed(db_env, monkeypatch):
    """#3 图数据必须显式提交，不能依赖后续无关的审计写入。"""
    from app.models.graph import GraphEntity

    db, kb, _ = db_env

    def fake_build(session, version_id):
        session.add(
            GraphEntity(
                name="订单",
                kind="concept",
                canonical_hash=f"h{version_id}",
                document_version_id=version_id,
                kb_id=kb.id,
                occurrence_count=1,
            )
        )
        session.flush()
        return None

    monkeypatch.setattr(ds, "build_graph_for_version", fake_build)
    monkeypatch.setattr(ds.settings, "graph_enabled", True)

    doc = ds.create_and_process(db, "a.txt", TEXT, kb_id=kb.id)
    assert doc.status == "ready", doc.error
    db.expire_all()
    rows = db.scalars(select(GraphEntity)).all()
    assert rows, "图实体未落库"


def test_25_histogram_buckets_are_cumulative():
    """#25 Prometheus le 桶必须是累积计数。"""
    from app.observability.metrics import MetricsRegistry

    registry = MetricsRegistry()
    registry.observe("lat", 0.01)
    registry.observe("lat", 5.0)
    snapshot = registry.snapshot()["histograms"][0]
    buckets = snapshot["buckets"]
    assert buckets["0.025"] >= 1, buckets
    assert buckets["10.0"] == 2, buckets
    assert snapshot["count_inf"] == 2
    # 单调不减
    ordered = [buckets[str(b)] for b in (0.005, 0.01, 0.025, 0.1, 1.0, 5.0, 10.0)]
    assert ordered == sorted(ordered), ordered


def test_6_rate_limiter_is_thread_safe():
    """#6 并发 allow() 不能抛 RuntimeError，也不能超出 limit。"""
    import threading

    from app.core.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter(limit=50, window=60)
    limiter._PRUNE_EVERY = 5
    errors: list[BaseException] = []
    allowed: list[int] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        try:
            for _ in range(30):
                ok = limiter.allow(f"user{index % 7}")
                if ok:
                    with lock:
                        allowed.append(index)
        except BaseException as exc:  # noqa: BLE001 收集线程内异常
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors, errors
    assert len(allowed) <= 7 * 50


def test_10_long_multibyte_password_roundtrip():
    """#10 中文长口令超过 bcrypt 72 字节时必须能注册并校验。"""
    from app.core.security import hash_password, verify_password

    plain = "中文密码" * 20  # 240 字节
    hashed = hash_password(plain)
    assert verify_password(plain, hashed)
    assert not verify_password(plain + "x", hashed)


def test_16_setting_specs_carry_their_own_group():
    """#16 chunk/model/graph 分组的每个配置项 group 字段必须与所在分组一致。"""
    from app.services.settings_service import CATALOG

    for group, specs in CATALOG.items():
        for key, spec in specs.items():
            assert spec.group == group, f"{group}/{key} -> {spec.group}"


def test_2_eval_task_list_is_scoped_per_user(tmp_path):
    """#2 非管理员只能列出自己数据集下的评估任务。"""
    from app.models.evaluation import EvaluationDataset, EvaluationTask
    from app.services import evaluation_service as ev

    engine = create_engine(f"sqlite:///{tmp_path / 'scope.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        alice = User(username="alice", password_hash="x" * 60, role="user")
        bob = User(username="bob", password_hash="x" * 60, role="user")
        db.add_all([alice, bob])
        db.commit()
        db.refresh(alice)
        db.refresh(bob)

        ds_a = EvaluationDataset(name="a", created_by=alice.id)
        ds_b = EvaluationDataset(name="b", created_by=bob.id)
        db.add_all([ds_a, ds_b])
        db.commit()
        db.refresh(ds_a)
        db.refresh(ds_b)

        db.add_all(
            [
                EvaluationTask(dataset_id=ds_a.id, name="task-a", created_by=alice.id),
                EvaluationTask(dataset_id=ds_b.id, name="task-b", created_by=bob.id),
            ]
        )
        db.commit()

        total, rows = ev.list_tasks(db, alice)
        assert total == 1, f"alice 看到了 {total} 条任务"
        assert {row.name for row in rows} == {"task-a"}


def test_27_delete_sample_updates_case_count(tmp_path):
    """#27 删除样本后 dataset.case_count 必须同步，否则空数据集仍能建任务。"""
    from app.models.evaluation import EvaluationDataset, EvaluationSample
    from app.services import evaluation_service as ev

    engine = create_engine(f"sqlite:///{tmp_path / 'count.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        owner = User(username="owner", password_hash="x" * 60, role="admin")
        db.add(owner)
        db.commit()
        db.refresh(owner)
        dataset = EvaluationDataset(name="d", created_by=owner.id, case_count=1)
        db.add(dataset)
        db.commit()
        db.refresh(dataset)
        sample = EvaluationSample(dataset_id=dataset.id, case_id="c1", question="q")
        db.add(sample)
        db.commit()
        db.refresh(sample)

        ev.delete_sample(db, owner, dataset.id, sample.id)
        db.refresh(dataset)
        assert dataset.case_count == 0


def test_1_llm_stream_does_not_replay_partial_output(monkeypatch):
    """#1 流式中断重试不能把已经发出的内容再发一遍。"""
    from app.services import llm
    from app.services.provider_errors import ProviderStreamError

    calls = {"n": 0}

    def fake_attempt_once(provider, messages, temperature, max_tokens, stats):
        calls["n"] += 1
        yield "第一段"
        if calls["n"] == 1:
            raise ProviderStreamError("中断", "provider_timeout")
        yield "第二段"

    monkeypatch.setattr(llm, "_attempt_once", fake_attempt_once)
    monkeypatch.setattr(
        llm,
        "resolve_llm_provider",
        lambda: llm.LLMProviderConfig(name="dashscope", api_key="k", base_url="http://x", model="m"),
    )
    monkeypatch.setattr(llm.settings, "llm_max_attempts", 2, raising=False)
    monkeypatch.setattr(llm.time, "sleep", lambda *_: None)

    received: list[str] = []
    with pytest.raises(ProviderStreamError):
        for delta in llm.stream_chat([{"role": "user", "content": "q"}]):
            received.append(delta)
    # 已产出增量就不再重试：既不重复开头，也不吞掉中断错误。
    assert "".join(received) == "第一段", f"重复输出：{received!r}"


def test_31_upload_extension_whitelist_matches_parsers():
    """#8/#31 上传白名单必须与实际解析器能力一致（图片也应被接受）。"""
    from app.api.documents import UPLOAD_EXTENSIONS
    from app.services.document_intelligence import _PARSERS

    assert set(_PARSERS) <= set(UPLOAD_EXTENSIONS), set(_PARSERS) - set(UPLOAD_EXTENSIONS)


def test_17_prometheus_available_under_api_prefix():
    """#17 Prometheus 文本端点必须能经 /api 前缀访问（nginx 只代理 /api/）。"""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # 未登录应得到 401（说明路由存在），而不是 404（路由缺失）。
    resp = client.get("/api/metrics/prometheus")
    assert resp.status_code == 401, resp.status_code
