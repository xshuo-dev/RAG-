"""R4 评估接口契约测试：数据集/样本/任务状态机（受控数据，不调用真实模型）。"""
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.evaluation import EvaluationDataset, EvaluationSample
from app.models.user import User
from app.services import evaluation_service as ev


def _stub_report(db, user, dataset, *, top_k=10, rerank_top_n=6, **_: object):
    return {
        "run_id": "test",
        "dataset": {"dataset_id": dataset.dataset_id, "version": "1", "case_count": len(dataset.cases)},
        "metrics": {f"hit_rate_at_{top_k}": 1.0, "context_recall": 1.0},
        "per_case": [
            {
                "id": case.id,
                "question": case.question,
                "category": case.category,
                "returned": 3,
                "context_recall": 1.0,
                "latency_ms": 1.0,
                "status": "PASS",
            }
            for case in dataset.cases
        ],
        "degraded": False,
        "rerank_statuses": ["none"],
        "evidence_level": "EV-S",
        "answer_quality_status": "BLOCKED",
    }


@pytest.fixture()
def eval_env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'eval.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        admin = User(username="evadm", password_hash=hash_password("AdmPass#2026"), role="admin")
        member = User(username="evmem", password_hash=hash_password("MemPass#2026"), role="user")
        stranger = User(username="evout", password_hash=hash_password("OutPass#2026"), role="user")
        db.add_all([admin, member, stranger])
        db.commit()
        db.refresh(admin)
        db.refresh(member)
        db.refresh(stranger)

        owner_ds = EvaluationDataset(name="自营数据集", description="admin 创建", created_by=admin.id)
        member_ds = EvaluationDataset(name="成员数据集", description="member 创建", created_by=member.id)
        db.add_all([owner_ds, member_ds])
        db.commit()
        db.refresh(owner_ds)
        db.refresh(member_ds)

        db.add_all(
            [
                EvaluationSample(
                    dataset_id=owner_ds.id,
                    case_id="c1",
                    question="七天无理由退货的条件是什么",
                    category="policy",
                    evidence_groups_json='[["七天", "无理由"]]',
                    sort_order=0,
                ),
                EvaluationSample(
                    dataset_id=owner_ds.id,
                    case_id="c2",
                    question="发票如何开具",
                    category="billing",
                    evidence_groups_json='[["发票", "开具"]]',
                    sort_order=1,
                ),
            ]
        )
        db.commit()
        owner_ds.case_count = 2
        db.commit()

    # 任务线程必须写入受控测试库，且不得触发真实检索
    monkeypatch.setattr(ev, "SessionLocal", factory)
    monkeypatch.setattr(ev, "evaluate_dataset", _stub_report)

    admin_ns = SimpleNamespace(id=admin.id, username="evadm", role="admin")
    member_ns = SimpleNamespace(id=member.id, username="evmem", role="user")
    stranger_ns = SimpleNamespace(id=stranger.id, username="evout", role="user")
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    def set_user(ns):
        app.dependency_overrides[get_current_user] = lambda: ns

    yield client, set_user, admin_ns, member_ns, stranger_ns, owner_ds, member_ds
    app.dependency_overrides.clear()


def _wait_status(client, task_id, expected, timeout=8.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        resp = client.get(f"/api/evaluation/tasks/{task_id}")
        assert resp.status_code == 200, resp.text
        last = resp.json()["status"]
        if last == expected:
            return last
        time.sleep(0.05)
    return last


@pytest.mark.contract
def test_metric_catalog_distinguishes_local_and_judge(eval_env):
    client, set_user, admin, _, _, _, _ = eval_env
    set_user(admin)
    resp = client.get("/api/evaluation/metrics/catalog")
    assert resp.status_code == 200
    body = resp.json()
    assert "hit_rate_at_k" in body["local_deterministic"]
    assert "faithfulness" in body["judge_required"]
    assert body["judge_status"] in ("BLOCKED", "NOT VERIFIED")


@pytest.mark.contract
def test_dataset_crud_lifecycle(eval_env):
    client, set_user, admin, _, _, _, _ = eval_env
    set_user(admin)

    created = client.post("/api/evaluation/datasets", json={"name": "新数据集", "description": "d"})
    assert created.status_code == 201, created.text
    ds_id = created.json()["id"]
    assert created.json()["case_count"] == 0

    listed = client.get("/api/evaluation/datasets")
    assert listed.status_code == 200
    assert any(d["id"] == ds_id for d in listed.json()["items"])

    detail = client.get(f"/api/evaluation/datasets/{ds_id}")
    assert detail.status_code == 200
    assert detail.json()["samples"] == []

    updated = client.put(f"/api/evaluation/datasets/{ds_id}", json={"name": "改名数据集"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "改名数据集"

    blank = client.put(f"/api/evaluation/datasets/{ds_id}", json={"name": "  "})
    assert blank.status_code == 400

    deleted = client.delete(f"/api/evaluation/datasets/{ds_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/evaluation/datasets/{ds_id}").status_code == 404


@pytest.mark.contract
def test_dataset_duplicate_name_conflict(eval_env):
    client, set_user, admin, _, _, _, _ = eval_env
    set_user(admin)
    dup = client.post("/api/evaluation/datasets", json={"name": "自营数据集"})
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "dataset_duplicate"


@pytest.mark.contract
def test_sample_add_list_and_delete(eval_env):
    client, set_user, admin, _, _, owner_ds, _ = eval_env
    set_user(admin)
    ds_id = owner_ds.id

    single = client.post(
        f"/api/evaluation/datasets/{ds_id}/samples",
        json={"id": "c3", "question": "运费怎么算", "evidence_groups": [["运费"]]},
    )
    assert single.status_code == 200, single.text
    assert single.json()["case_count"] == 3

    # 单条添加为合并写入，保留已有样本，case_count 累计
    listed = client.get(f"/api/evaluation/datasets/{ds_id}/samples")
    assert listed.status_code == 200
    assert listed.json()["total"] == 3
    assert [item["case_id"] for item in listed.json()["items"]] == ["c1", "c2", "c3"]

    bad = client.post(
        f"/api/evaluation/datasets/{ds_id}/samples",
        json={"id": "c4", "question": "缺证据"},
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] == "validation_error"

    imported = client.post(
        f"/api/evaluation/datasets/{ds_id}/samples/import",
        json={
            "cases": [
                {"id": "c1", "question": "q1", "evidence_groups": [["a"]], "category": "cat"},
                {"id": "c2", "question": "q2", "evidence_groups": [["b"]]},
            ]
        },
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["case_count"] == 2

    sample_id = client.get(f"/api/evaluation/datasets/{ds_id}/samples").json()["items"][0]["id"]
    removed = client.delete(f"/api/evaluation/datasets/{ds_id}/samples/{sample_id}")
    assert removed.status_code == 200
    assert client.get(f"/api/evaluation/datasets/{ds_id}/samples").json()["total"] == 1


@pytest.mark.contract
def test_task_create_blocked_on_empty_dataset(eval_env):
    client, set_user, admin, _, _, _, _ = eval_env
    set_user(admin)
    empty_id = client.post("/api/evaluation/datasets", json={"name": "空数据集"}).json()["id"]
    resp = client.post(f"/api/evaluation/tasks?dataset_id={empty_id}", json={"name": "t"})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "dataset_empty"


@pytest.mark.contract
def test_task_state_machine_and_results(eval_env):
    client, set_user, admin, _, _, owner_ds, _ = eval_env
    set_user(admin)
    ds_id = owner_ds.id

    created = client.post(
        f"/api/evaluation/tasks?dataset_id={ds_id}",
        json={"name": "回归评估", "top_k": 5, "rerank_top_n": 3},
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    assert created.json()["status"] == "PENDING"
    assert created.json()["total_cases"] == 2

    started = client.post(f"/api/evaluation/tasks/{task_id}/start")
    assert started.status_code == 200
    assert started.json()["status"] == "RUNNING"

    assert _wait_status(client, task_id, "COMPLETED") == "COMPLETED"

    results = client.get(f"/api/evaluation/tasks/{task_id}/results")
    assert results.status_code == 200
    body = results.json()
    assert body["metrics"]["hit_rate_at_5"] == 1.0
    assert len(body["per_case"]) == 2
    assert body["answer_quality_status"] == "BLOCKED"

    sample = client.get(f"/api/evaluation/tasks/{task_id}/samples/c1")
    assert sample.status_code == 200
    assert sample.json()["id"] == "c1"

    missing = client.get(f"/api/evaluation/tasks/{task_id}/samples/nope")
    assert missing.status_code == 404

    # 已完成不可重复启动、不可取消
    assert client.post(f"/api/evaluation/tasks/{task_id}/start").status_code == 409
    assert client.post(f"/api/evaluation/tasks/{task_id}/cancel").status_code == 409

    listed = client.get("/api/evaluation/tasks", params={"dataset_id": ds_id})
    assert listed.status_code == 200
    assert any(t["id"] == task_id for t in listed.json()["items"])

    removed = client.delete(f"/api/evaluation/tasks/{task_id}")
    assert removed.status_code == 200
    assert client.get(f"/api/evaluation/tasks/{task_id}").status_code == 404


@pytest.mark.contract
def test_task_cancel_before_finish(eval_env):
    client, set_user, admin, _, _, owner_ds, _ = eval_env
    set_user(admin)
    ds_id = owner_ds.id
    task_id = client.post(f"/api/evaluation/tasks?dataset_id={ds_id}", json={}).json()["id"]
    assert client.post(f"/api/evaluation/tasks/{task_id}/cancel").status_code == 200
    body = client.get(f"/api/evaluation/tasks/{task_id}").json()
    assert body["status"] == "CANCELLED"
    assert body["finished_at"] != ""


@pytest.mark.contract
def test_task_failure_is_recorded(eval_env, monkeypatch):
    client, set_user, admin, _, _, owner_ds, _ = eval_env
    set_user(admin)
    ds_id = owner_ds.id

    def boom(*_args, **_kwargs):
        raise RuntimeError("检索执行失败")

    monkeypatch.setattr(ev, "evaluate_dataset", boom)
    task_id = client.post(f"/api/evaluation/tasks?dataset_id={ds_id}", json={}).json()["id"]
    assert client.post(f"/api/evaluation/tasks/{task_id}/start").status_code == 200
    assert _wait_status(client, task_id, "FAILED") == "FAILED"
    body = client.get(f"/api/evaluation/tasks/{task_id}").json()
    assert "RuntimeError" in body["error"]


@pytest.mark.contract
def test_dataset_permission_isolation(eval_env):
    client, set_user, admin, member, stranger, owner_ds, member_ds = eval_env

    set_user(member)
    items = client.get("/api/evaluation/datasets").json()["items"]
    assert {d["id"] for d in items} == {member_ds.id}
    assert client.get(f"/api/evaluation/datasets/{owner_ds.id}").status_code == 403

    set_user(stranger)
    assert client.get("/api/evaluation/datasets").json()["total"] == 0
    assert client.get(f"/api/evaluation/datasets/{member_ds.id}").status_code == 403
    assert client.delete(f"/api/evaluation/datasets/{member_ds.id}").status_code == 403

    set_user(admin)
    assert client.get(f"/api/evaluation/datasets/{owner_ds.id}").status_code == 200


@pytest.mark.contract
def test_dataset_delete_cascades_samples_and_tasks(eval_env):
    client, set_user, admin, _, _, owner_ds, _ = eval_env
    set_user(admin)
    ds_id = owner_ds.id
    task_id = client.post(f"/api/evaluation/tasks?dataset_id={ds_id}", json={}).json()["id"]
    assert client.delete(f"/api/evaluation/datasets/{ds_id}").status_code == 200
    assert client.get(f"/api/evaluation/tasks/{task_id}").status_code == 404


@pytest.mark.contract
def test_results_absent_before_run(eval_env):
    client, set_user, admin, _, _, _, member_ds = eval_env
    set_user(admin)
    member_ds.case_count = 0
    ds_id = member_ds.id
    client.post(
        f"/api/evaluation/datasets/{ds_id}/samples",
        json={"id": "x1", "question": "q", "evidence_groups": [["a"]]},
    )
    task_id = client.post(f"/api/evaluation/tasks?dataset_id={ds_id}", json={}).json()["id"]
    resp = client.get(f"/api/evaluation/tasks/{task_id}/results")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "task_no_results"


@pytest.mark.contract
def test_unauthorized_requires_auth(eval_env):
    client, set_user, admin, _, _, _, _ = eval_env
    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/api/evaluation/datasets").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: admin
