"""R5 管理接口契约测试：Provider/Models、Settings、Backup（受控数据，不调用真实模型）。"""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import get_current_user, hash_password
from app.main import app
from app.models.knowledge import ChunkRecord
from app.models.user import User
from app.services.rerank import rerank_reset


@pytest.fixture()
def mgmt_env(tmp_path, monkeypatch):
    # 让备份与存储都落在临时目录，绝不触碰真实数据
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    # 必须修改路径配置字段：sqlite_abs / backup_abs 等是只读 property，直接赋值会失败
    monkeypatch.setattr(settings, "sqlite_path", str(data_dir / "app.db"))
    monkeypatch.setattr(settings, "milvus_db_path", str(data_dir / "milvus.db"))
    monkeypatch.setattr(settings, "upload_dir", str(data_dir / "uploads"))
    monkeypatch.setattr(settings, "backup_dir", str(data_dir / "backups"))
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    monkeypatch.setattr(settings, "embedding_provider", "local_hash")
    Path(settings.upload_abs).mkdir(parents=True, exist_ok=True)
    Path(settings.milvus_db_abs).mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{tmp_path / 'mgmt.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        admin = User(username="mdadm", password_hash=hash_password("AdmPass#2026"), role="admin")
        member = User(username="mdmem", password_hash=hash_password("MemPass#2026"), role="user")
        db.add_all([admin, member])
        db.commit()
        db.refresh(admin)
        db.refresh(member)

    admin_ns = SimpleNamespace(id=admin.id, username="mdadm", role="admin")
    member_ns = SimpleNamespace(id=member.id, username="mdmem", role="user")
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    def set_user(ns):
        app.dependency_overrides[get_current_user] = lambda: ns

    yield client, set_user, admin_ns, member_ns, factory
    app.dependency_overrides.clear()


@pytest.mark.contract
def test_provider_list_covers_all_types_without_secrets(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    resp = client.get("/api/models/providers")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert {item["provider_type"] for item in items} == {"llm", "embedding", "rerank", "ocr", "judge"}
    for item in items:
        assert "api_key" not in json.dumps(item)
        assert item["configured"] is False
        assert item["state"] in (
            "BLOCKED",
            "PASS",
            "NOT VERIFIED",
            "AVAILABLE",
            "DEGRADED",
            "QUOTA_EXHAUSTED",
            "AUTH_ERROR",
            "DISABLED",
            "CONFIGURED",
        )


@pytest.mark.contract
def test_provider_detail_unknown_returns_404(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    assert client.get("/api/models/providers/nope").status_code == 404


@pytest.mark.contract
def test_model_catalog_marks_current(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    resp = client.get("/api/models/catalog", params={"provider_type": "llm"})
    assert resp.status_code == 200
    items = resp.json()["items"]
    current = [item for item in items if item["current"]]
    assert len(current) == 1
    assert current[0]["model"] == settings.llm_model
    by_name = {item["model"]: item for item in items}
    assert by_name[settings.llm_model]["credential_provider"] == "dashscope"
    assert by_name[settings.llm_model]["needs_probe"] is True


@pytest.mark.contract
def test_probe_without_credentials_is_blocked_not_fake_pass(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    resp = client.post("/api/models/providers/probe", json={"provider_type": "llm"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is False
    assert body["state"] == "BLOCKED"
    assert "已配置" not in body["detail"]
    assert body["probe"]["id"] > 0
    assert body["probe"]["checked_at"]
    assert body["probe"]["state"] == "BLOCKED"


@pytest.mark.contract
def test_probe_history_persists_and_is_filterable(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    first = client.post("/api/models/providers/probe", json={"provider_type": "llm"}).json()
    second = client.post("/api/models/providers/probe", json={"provider_type": "rerank"}).json()
    assert first["probe"]["id"] != second["probe"]["id"]

    history = client.get("/api/models/providers/probes", params={"limit": 20})
    assert history.status_code == 200
    body = history.json()
    assert body["total"] >= 2
    assert {"llm", "rerank"} <= {item["provider_type"] for item in body["items"]}
    assert "sk-" not in json.dumps(body)

    llm_only = client.get("/api/models/providers/probes", params={"provider_type": "llm"}).json()
    assert llm_only["total"] >= 1
    assert {item["provider_type"] for item in llm_only["items"]} == {"llm"}

    latest = client.get("/api/models/providers/probes/latest").json()
    latest_by_type = {item["provider_type"]: item for item in latest["items"]}
    assert latest_by_type["llm"]["id"] == first["probe"]["id"]
    assert latest_by_type["rerank"]["id"] == second["probe"]["id"]


@pytest.mark.contract
def test_probe_records_do_not_count_as_generation_tokens(mgmt_env):
    from app.observability.metrics import metrics

    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    before = metrics.snapshot()
    before_generation = sum(
        item["value"] for item in before["counters"] if item["name"] == "llm_generation_requests_total"
    )
    before_tokens = sum(item["value"] for item in before["counters"] if item["name"] == "llm_tokens_total")

    client.post("/api/models/providers/probe", json={"provider_type": "llm"})

    after = metrics.snapshot()
    after_generation = sum(
        item["value"] for item in after["counters"] if item["name"] == "llm_generation_requests_total"
    )
    after_tokens = sum(item["value"] for item in after["counters"] if item["name"] == "llm_tokens_total")
    probes = sum(item["value"] for item in after["counters"] if item["name"] == "provider_probe_total")

    assert after_generation == before_generation
    assert after_tokens == before_tokens
    assert probes > 0


@pytest.mark.contract
def test_probe_success_is_persisted_without_fake_real_call(mgmt_env, monkeypatch):
    """用受控 ProviderStatus 验证成功结果的持久化；不代表真实外部调用成功。"""
    from app.api import models as models_api
    from app.services.provider_gateway import ProviderStatus

    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    status = ProviderStatus(
        provider_type="llm",
        provider="deepseek",
        configured=True,
        model="deepseek-chat",
        state="AVAILABLE",
        detail="受控测试状态",
        latency_ms=12.5,
    )
    status.last_verified = "2026-12-01 00:00:00"
    monkeypatch.setattr(models_api.gw, "probe", lambda _type: status)

    resp = client.post("/api/models/providers/probe", json={"provider_type": "llm"})
    assert resp.status_code == 200
    assert resp.json()["probe"]["state"] == "AVAILABLE"

    latest = client.get("/api/models/providers/probes/latest").json()
    assert latest["items"][0]["state"] == "AVAILABLE"
    assert latest["items"][0]["stale"] is False


@pytest.mark.contract
def test_llm_catalog_separates_deepseek_and_dashscope_credentials(mgmt_env, monkeypatch):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    monkeypatch.setattr(settings, "llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_api_key", "deepseek-test-key")
    monkeypatch.setattr(settings, "dashscope_api_key", "")

    resp = client.get("/api/models/catalog", params={"provider_type": "llm"})
    assert resp.status_code == 200
    by_name = {item["model"]: item for item in resp.json()["items"]}
    assert by_name["deepseek-chat"]["current"] is True
    assert by_name["deepseek-chat"]["provider"] == "deepseek"
    assert by_name["deepseek-chat"]["configured"] is True
    assert by_name["qwen-plus"]["provider"] == "dashscope"
    assert by_name["qwen-plus"]["configured"] is False


@pytest.mark.contract
def test_rerank_circuit_status_and_reset_endpoints(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    rerank_reset()

    status_resp = client.get("/api/models/providers/rerank/circuit")
    assert status_resp.status_code == 200
    assert status_resp.json()["state"] == "closed"

    reset_resp = client.post("/api/models/providers/rerank/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["failures"] == 0


@pytest.mark.contract
def test_probe_unknown_type_404(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    assert client.post("/api/models/providers/probe", json={"provider_type": "nope"}).status_code == 404


@pytest.mark.contract
def test_provider_switch_validation(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    bad_type = client.post("/api/models/providers/switch", json={"provider_type": "nope", "provider": "x"})
    assert bad_type.status_code == 404

    unsupported = client.post(
        "/api/models/providers/switch",
        json={"provider_type": "llm", "provider": "openai"},
    )
    assert unsupported.status_code == 400

    ok = client.post(
        "/api/models/providers/switch",
        json={"provider_type": "rerank", "provider": "lexical"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["provider"] == "lexical"


@pytest.mark.contract
def test_embedding_switch_allowed_on_empty_index(mgmt_env, monkeypatch):
    """空库没有可丢的向量，切换 Embedding 不该被拦（否则全新部署无法选模型）。"""
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    monkeypatch.setattr(settings, "embedding_provider", "local_hash", raising=False)
    resp = client.post(
        "/api/models/providers/switch",
        json={"provider_type": "embedding", "provider": "dashscope"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["provider"] == "dashscope"


@pytest.mark.contract
def test_embedding_switch_guarded_when_index_has_chunks(mgmt_env, monkeypatch):
    """已有 active chunk 时切换必须被拦，要求先走迁移重建索引。"""
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    monkeypatch.setattr(settings, "embedding_provider", "local_hash", raising=False)
    with _factory() as db:
        db.add(
            ChunkRecord(
                chunk_id="chunk-guard-1",
                document_version_id=1,
                doc_id=1,
                kb_id=1,
                workspace_id=1,
                ordinal=0,
                text="退货政策",
                char_count=4,
                page=1,
                section="",
                kind="paragraph",
                content_hash="a" * 64,
                metadata_json="{}",
                active=True,
            )
        )
        db.commit()

    resp = client.post(
        "/api/models/providers/switch",
        json={"provider_type": "embedding", "provider": "dashscope"},
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "embedding_switch_requires_reindex"


@pytest.mark.contract
def test_settings_read_groups_and_update_validation(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    resp = client.get("/api/settings")
    assert resp.status_code == 200
    groups = resp.json()["groups"]
    assert {"retrieval", "chunk", "model", "graph"} <= set(groups)

    updated = client.put("/api/settings/retrieval", json={"changes": {"retrieve_top_k": 8}})
    assert updated.status_code == 200, updated.text
    values = {item["key"]: item["value"] for item in updated.json()}
    assert values["retrieve_top_k"] == 8

    out_of_range = client.put("/api/settings/retrieval", json={"changes": {"retrieve_top_k": 9999}})
    assert out_of_range.status_code == 400

    unknown_payload = {"changes": {"jwt_secret": "x"}}
    unknown = client.put("/api/settings/retrieval", json=unknown_payload)
    assert unknown.status_code == 400


@pytest.mark.contract
def test_settings_reset_requires_confirmation(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    client.put("/api/settings/retrieval", json={"changes": {"retrieve_top_k": 8}})

    refused = client.post("/api/settings/retrieval/reset", json={"confirm": False})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "confirmation_required"

    reset = client.post("/api/settings/retrieval/reset", json={"confirm": True})
    assert reset.status_code == 200
    values = {item["key"]: item["value"] for item in reset.json()["items"]}
    assert values["retrieve_top_k"] == 12


@pytest.mark.contract
def test_settings_security_and_server_info_hide_secrets(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    sec = client.get("/api/settings/security")
    assert sec.status_code == 200
    body = sec.json()
    assert body["sensitive_env_writable"] is False
    # 仅返回状态标记，绝不返回密钥明文或值
    assert body["jwt_secret_configured"] in (True, False)
    assert "sk-" not in json.dumps(body)

    server = client.get("/api/settings/server")
    assert server.status_code == 200
    assert server.json()["app_version"] == settings.app_version


@pytest.mark.contract
def test_user_settings_are_isolated_per_user(mgmt_env):
    client, set_user, admin, member, _factory = mgmt_env

    set_user(admin)
    updated = client.put("/api/settings/user", json={"changes": {"theme": "dark"}})
    assert updated.status_code == 200

    set_user(member)
    member_view = client.get("/api/settings/user").json()["items"]
    assert all(item["value"] != "dark" for item in member_view)

    set_user(admin)
    restored = client.get("/api/settings/user").json()["items"]
    assert any(item["value"] == "dark" for item in restored)


@pytest.mark.contract
def test_global_settings_write_requires_admin(mgmt_env):
    client, set_user, _admin, member, _factory = mgmt_env
    set_user(member)
    assert (
        client.put("/api/settings/retrieval", json={"changes": {"retrieve_top_k": 11}}).status_code
        == 403
    )
    assert client.post("/api/settings/retrieval/reset", json={"confirm": True}).status_code == 403
    assert client.get("/api/settings/server").status_code == 403
    assert client.get("/api/settings/security").status_code == 403


@pytest.mark.contract
def test_provider_mutations_require_admin(mgmt_env):
    client, set_user, _admin, member, _factory = mgmt_env
    set_user(member)
    assert client.post("/api/models/providers/probe", json={"provider_type": "llm"}).status_code == 403
    assert (
        client.post(
            "/api/models/providers/switch",
            json={"provider_type": "rerank", "provider": "lexical"},
        ).status_code
        == 403
    )
    assert client.post("/api/models/providers/rerank/reset").status_code == 403


@pytest.mark.contract
def test_backup_create_list_detail_excludes_secrets(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    created = client.post("/api/backups", json={"name": "test-backup-1"})
    assert created.status_code == 201, created.text
    backup_id = created.json()["id"]
    body = created.json()
    assert body["status"] == "created"
    assert body["present"] is True
    assert len(body["checksum_sha256"]) == 64

    listed = client.get("/api/backups")
    assert listed.status_code == 200
    assert any(item["id"] == backup_id for item in listed.json()["items"])

    detail = client.get(f"/api/backups/{backup_id}")
    assert detail.status_code == 200
    label = detail.json()["excluded"][0]
    assert ".env" in label and "API Key" in label

    dup = client.post("/api/backups", json={"name": "test-backup-1"})
    assert dup.status_code == 409


@pytest.mark.contract
def test_backup_never_contains_env_or_secret_files(mgmt_env):
    """真实 .env 与密钥文件绝不进入备份目录。"""
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    uploads = Path(settings.upload_abs)
    (uploads / "real.env").write_text("DASHSCOPE_API_KEY=sk-secret", encoding="utf-8")
    (uploads / "credentials.json").write_text('{"api_key": "sk-secret"}', encoding="utf-8")
    (uploads / "safe.txt").write_text("hello", encoding="utf-8")

    backup_id = client.post("/api/backups", json={"name": "secret-check"}).json()["id"]
    directory = Path(client.get(f"/api/backups/{backup_id}").json()["directory"])

    names = [item.name for item in directory.rglob("*")]
    assert "real.env" not in names
    assert "credentials.json" not in names
    assert "safe.txt" in names


@pytest.mark.contract
def test_backup_verify_and_download(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    backup_id = client.post("/api/backups", json={"name": "verify-me"}).json()["id"]

    verified = client.post(f"/api/backups/{backup_id}/verify")
    assert verified.status_code == 200
    assert verified.json()["status"] == "PASS"

    download = client.get(f"/api/backups/{backup_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"


@pytest.mark.contract
def test_backup_verify_detects_tampering(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    # 确保源 SQLite 存在，备份才会包含该文件，才能检测篡改
    Path(settings.sqlite_abs).write_text("source-db", encoding="utf-8")
    backup_id = client.post("/api/backups", json={"name": "tamper-me"}).json()["id"]

    directory = Path(client.get(f"/api/backups/{backup_id}").json()["directory"])
    (directory / "sqlite" / "app.db").write_text("tampered", encoding="utf-8")

    verified = client.post(f"/api/backups/{backup_id}/verify")
    assert verified.status_code == 409
    assert verified.json()["detail"]["code"] == "backup_verification_failed"


@pytest.mark.contract
def test_backup_permission_requires_admin(mgmt_env):
    client, set_user, admin, member, _factory = mgmt_env
    set_user(member)
    assert client.get("/api/backups").status_code == 403
    assert client.post("/api/backups", json={}).status_code == 403
    set_user(admin)
    assert client.get("/api/backups").status_code == 200


@pytest.mark.contract
def test_restore_precheck_blocks_when_backup_missing(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    backup_id = client.post("/api/backups", json={"name": "precheck"}).json()["id"]

    shutil.rmtree(Path(client.get(f"/api/backups/{backup_id}").json()["directory"]))
    resp = client.post(f"/api/backups/{backup_id}/restore-precheck")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "backup_missing"


@pytest.mark.contract
def test_restore_requires_confirmation_and_keeps_rollback(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)

    uploads = Path(settings.upload_abs)
    (uploads / "keep.txt").write_text("current", encoding="utf-8")

    backup_id = client.post("/api/backups", json={"name": "to-restore"}).json()["id"]
    (uploads / "keep.txt").write_text("current-changed", encoding="utf-8")

    refused = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": False})
    assert refused.status_code == 400

    restored = client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["status"] == "PASS"
    assert body["rollback_backup_id"] > 0
    assert any(item.startswith("uploads/") for item in body["replaced"])

    # 恢复后内容回到备份时的状态
    assert (uploads / "keep.txt").read_text(encoding="utf-8") == "current"

    # 回滚备份确实存在且可校验
    rollback = client.get(f"/api/backups/{body['rollback_backup_id']}")
    assert rollback.status_code == 200
    assert rollback.json()["present"] is True


@pytest.mark.contract
def test_restore_records_audit_and_status(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    backup_id = client.post("/api/backups", json={"name": "audit-me"}).json()["id"]
    client.post(f"/api/backups/{backup_id}/restore", json={"confirm": True})

    detail = client.get(f"/api/backups/{backup_id}").json()
    assert detail["status"] == "restored"
    assert detail["restored_at"] != ""


@pytest.mark.contract
def test_backup_name_validation(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    set_user(admin)
    bad = client.post("/api/backups", json={"name": "bad/../name"})
    assert bad.status_code == 400


@pytest.mark.contract
def test_models_and_settings_require_auth(mgmt_env):
    client, set_user, admin, _, _factory = mgmt_env
    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/api/models/providers").status_code == 401
    assert client.get("/api/settings").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: admin
