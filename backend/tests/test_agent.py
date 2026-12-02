"""P4 Agentic RAG tests: planning, stop rules, citations, scope, and API contract."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agent import orchestrator
from app.agent.evidence import assess_evidence
from app.agent.planner import HeuristicPlanner
from app.api import agent as agent_module
from app.core.database import Base, get_db
from app.core.security import get_current_user
from app.main import app
from app.models.document import Document
from app.models.knowledge import ChunkRecord, DocumentVersion, KnowledgeBase, KnowledgeBaseMember, Workspace
from app.models.user import User
from app.schemas.chat import SourceOut
from app.services.query_understanding import analyze_query
from app.services.retrieval import RetrievalScope, resolve_retrieval_scope


def _source(index: int, text: str, score: float = 0.9) -> SourceOut:
    return SourceOut(
        doc_id=1,
        filename="policy.txt",
        text=text,
        score=score,
        chunk_id=f"chunk-{index}",
        version_id=11,
    )


def test_planner_decomposes_subqueries_and_outline_for_structure():
    plan = HeuristicPlanner().plan(analyze_query("退货政策；物流多久到？"))
    queries = [step.query for step in plan.steps]
    assert "退货政策" in queries
    assert "物流多久到" in queries
    assert len(queries) >= 2

    structure = HeuristicPlanner().plan(analyze_query("请说明文档有哪些部分"))
    assert any(step.action == "outline" for step in structure.steps)


def test_evidence_assessment_requires_all_subqueries():
    sources = [_source(1, "退货 退款 政策")]
    result = assess_evidence(
        ["退货政策", "物流时效"],
        sources,
        min_overlap=0.15,
        required_coverage=0.5,
        min_sources=1,
    )
    assert result.sufficient is False
    assert result.covered_subqueries == ["退货政策"]
    assert result.uncovered_subqueries == ["物流时效"]

    sufficient = assess_evidence(
        ["退货政策"],
        sources,
        min_overlap=0.15,
        required_coverage=0.5,
        min_sources=1,
    )
    assert sufficient.sufficient is True


def _scope(tmp_path) -> RetrievalScope:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'agent-scope.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        workspace = Workspace(name="Default", slug="default")
        reader = User(username="reader", password_hash="x", role="user")
        db.add_all([workspace, reader])
        db.commit()
        kb = KnowledgeBase(workspace_id=workspace.id, name="KB", slug="kb")
        db.add(kb)
        db.commit()
        db.add(KnowledgeBaseMember(kb_id=kb.id, user_id=reader.id, permission="read"))
        doc = Document(
            filename="policy.txt",
            file_type="txt",
            kb_id=kb.id,
            workspace_id=workspace.id,
            status="ready",
            active_version_id=None,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        version = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            content_sha256="0" * 64,
            filename=doc.filename,
            mime_type="text/plain",
            status="ready",
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        doc.active_version_id = version.id
        db.commit()
        reader_id = reader.id
        kb_id = kb.id
    with factory() as db:
        user = db.get(User, reader_id)
        return resolve_retrieval_scope(db, user, kb_ids=[kb_id])


def _patch_retrieval(monkeypatch, sources: list[SourceOut]):
    calls = []
    result_sources = sources

    class _Result:
        sources = result_sources
        trace = {"selected": len(sources)}
        degraded = False
        warnings = []
        tool = "knowledge_search"

        def run(self, query, **_kwargs):
            calls.append(query)
            return self

    monkeypatch.setattr(
        orchestrator,
        "KnowledgeSearchTool",
        lambda _scope: _Result(),
    )
    return calls


@pytest.fixture()
def agent_env(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.settings, "agent_answer_provider", "extractive", raising=False)
    monkeypatch.setattr(orchestrator.settings, "agent_min_evidence", 1, raising=False)
    monkeypatch.setattr(orchestrator.settings, "agent_min_coverage", 0.5, raising=False)
    monkeypatch.setattr(orchestrator.settings, "agent_min_overlap", 0.15, raising=False)
    return tmp_path


def test_agent_stops_when_evidence_is_sufficient(agent_env, monkeypatch):
    calls = _patch_retrieval(monkeypatch, [_source(1, "商品支持七天无理由退货，退款将在三日内完成。")])
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "商品如何退货？")
    assert result.stop_reason == "evidence_sufficient"
    assert result.status == "PASS"
    assert result.answer_mode == "extractive"
    assert result.evidence_level == "EV-S"
    assert result.citations["valid"] is True
    assert len(calls) == 1


def test_agent_respects_max_steps_and_tool_calls(agent_env, monkeypatch):
    calls = _patch_retrieval(monkeypatch, [])
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-limits.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        scope = _scope(agent_env)
        by_max_steps = orchestrator.run_agent(db, scope, "退货政策；物流时效", max_steps=1)
        by_tools = orchestrator.run_agent(db, scope, "退货政策；物流时效", max_tool_calls=1)
    assert by_max_steps.stop_reason == "max_steps"
    assert by_tools.stop_reason == "max_tool_calls"
    assert len(calls) == 2


def test_agent_timeout_stop_reason(agent_env, monkeypatch):
    _patch_retrieval(monkeypatch, [])
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-timeout.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(
            db,
            _scope(agent_env),
            "退货政策；物流时效",
            timeout_seconds=-1,
        )
    assert result.stop_reason == "timeout"
    assert result.status == "PARTIAL"
    assert result.answer == "知识库中暂无相关信息。"


def test_agent_no_evidence_does_not_call_llm(agent_env, monkeypatch):
    _patch_retrieval(monkeypatch, [])
    llm_calls = []
    monkeypatch.setattr(
        orchestrator,
        "llm_answer",
        lambda *_args: llm_calls.append(1) or "forged",
    )
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-no-evidence.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "知识库没有的信息")
    assert result.answer == "知识库中暂无相关信息。"
    assert result.stop_reason == "insufficient_evidence"
    assert llm_calls == []


def test_extractive_answer_uses_verbatim_sentences_with_citations():
    sources = [
        _source(1, "商品支持七天无理由退货。退款将在三个工作日内完成。"),
        _source(2, "物流通常三到五日送达。"),
    ]
    answer = orchestrator.extractive_answer("商品如何退货和退款？", ["商品如何退货和退款"], sources)
    assert "[1] 商品支持七天无理由退货。" in answer
    assert "退款将在三个工作日内完成。" in answer
    cited_text = answer.replace("[1] ", "")
    assert all(sentence in sources[0].text for sentence in cited_text.splitlines())


def test_forced_llm_without_credentials_returns_blocked(agent_env, monkeypatch):
    _patch_retrieval(monkeypatch, [_source(1, "商品支持七天无理由退货。")])
    monkeypatch.setattr(orchestrator.settings, "agent_answer_provider", "llm", raising=False)
    monkeypatch.setattr(orchestrator.settings, "dashscope_api_key", "", raising=False)
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-llm-blocked.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "商品如何退货？")
    assert result.status == "BLOCKED"
    assert result.stop_reason == "llm_blocked"
    assert result.answer_mode == "llm"


def test_agent_provider_http_error_is_blocked_not_failed(agent_env, monkeypatch):
    """Provider 返回 402/401/429 时属于外部阻塞，必须标记 BLOCKED 而不是 FAIL。"""
    from app.services.provider_errors import ProviderHTTPError

    _patch_retrieval(monkeypatch, [_source(1, "商品支持七天无理由退货。")])
    monkeypatch.setattr(orchestrator.settings, "agent_answer_provider", "llm", raising=False)
    monkeypatch.setattr(orchestrator.settings, "dashscope_api_key", "test-key", raising=False)

    def fake_llm(*_args, **_kwargs):
        raise ProviderHTTPError(402, "provider_quota")

    monkeypatch.setattr(orchestrator, "llm_answer", fake_llm)
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-http-blocked.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "商品如何退货？")
    assert result.status == "BLOCKED"
    assert result.stop_reason == "llm_blocked"
    assert result.answer == orchestrator.LLM_BLOCKED_ANSWER


def test_agent_records_llm_token_stats_in_trace(agent_env, monkeypatch):
    """LLM 分支必须把真实 LLMCallStats 写入 trace，而不是估算或留空。"""
    _patch_retrieval(monkeypatch, [_source(1, "商品支持七天无理由退货。")])
    monkeypatch.setattr(orchestrator.settings, "agent_answer_provider", "llm", raising=False)
    monkeypatch.setattr(orchestrator.settings, "dashscope_api_key", "test-key", raising=False)

    def fake_llm(question, sources, *, stats=None):
        if stats is not None:
            stats.prompt_tokens = 42
            stats.completion_tokens = 8
            stats.total_tokens = 50
            stats.latency_ms = 123.4
            stats.attempts = 1
            stats.finished = True
        return "[1] 商品支持七天无理由退货。"

    monkeypatch.setattr(orchestrator, "llm_answer", fake_llm)
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-llm-stats.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "商品如何退货？")
    assert result.trace["llm"]["attempted"] is True
    assert result.trace["llm"]["total_tokens"] == 50
    assert result.trace["llm"]["prompt_tokens"] == 42
    assert result.trace["llm"]["completion_tokens"] == 8
    assert result.trace["llm"]["model"] == orchestrator.settings.llm_model


def test_extractive_agent_does_not_mark_llm_attempted(agent_env, monkeypatch):
    _patch_retrieval(monkeypatch, [_source(1, "商品支持七天无理由退货，退款将在三日内完成。")])
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-extractive-trace.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(db, _scope(agent_env), "商品如何退货？")
    assert result.answer_mode == "extractive"
    assert result.trace["llm"]["attempted"] is False
    assert result.trace["llm"]["total_tokens"] == 0


def test_agent_refines_retrieval_on_evidence_gap(agent_env, monkeypatch):
    """静态计划耗尽且证据不足时，应按未覆盖子查询补充检索（多轮）。"""
    _patch_retrieval(
        monkeypatch,
        [_source(1, "商品支持七天无理由退货，退款将在三日内完成。")],
    )
    engine = create_engine(
        f"sqlite:///{agent_env / 'agent-refine.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        result = orchestrator.run_agent(
            db,
            _scope(agent_env),
            "退货政策；物流时效",
            max_steps=6,
        )
    assert result.trace["refinements"] >= 1
    assert any(step.get("reason") == "evidence_gap_refine" for step in result.steps)


@pytest.fixture()
def agent_api_env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'agent-api.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        reader = User(username="reader", password_hash="x", role="user")
        workspace = Workspace(name="Default", slug="default")
        db.add_all([reader, workspace])
        db.commit()
        kb1 = KnowledgeBase(workspace_id=workspace.id, name="One", slug="one")
        kb2 = KnowledgeBase(workspace_id=workspace.id, name="Two", slug="two")
        db.add_all([kb1, kb2])
        db.commit()
        db.add(KnowledgeBaseMember(kb_id=kb1.id, user_id=reader.id, permission="read"))
        doc = Document(
            filename="policy.txt",
            file_type="txt",
            kb_id=kb1.id,
            workspace_id=workspace.id,
            status="ready",
            active_version_id=None,
        )
        chunk = ChunkRecord(
            chunk_id="chunk-1",
            kb_id=kb1.id,
            workspace_id=workspace.id,
            ordinal=1,
            text="商品支持七天无理由退货。",
            char_count=13,
            section="售后",
            content_hash="0" * 64,
            active=True,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        version = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            content_sha256="0" * 64,
            filename=doc.filename,
            mime_type="text/plain",
            status="ready",
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        chunk.document_version_id = version.id
        chunk.doc_id = doc.id
        db.add(chunk)
        db.commit()
        doc.active_version_id = version.id
        db.commit()
        ids = SimpleNamespace(reader_id=reader.id, kb1=kb1.id, kb2=kb2.id, doc=doc.id, version=version.id)

    reader_user = SimpleNamespace(id=ids.reader_id, username="reader", role="user")
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: reader_user
    monkeypatch.setattr(orchestrator.settings, "agent_answer_provider", "extractive", raising=False)
    yield TestClient(app), ids
    app.dependency_overrides.clear()


@pytest.mark.contract
def test_agent_endpoint_returns_evidence_trace_and_citations(agent_api_env, monkeypatch):
    client, ids = agent_api_env
    monkeypatch.setattr(
        agent_module,
        "run_agent",
        lambda *args, **kwargs: SimpleNamespace(
            status="PASS",
            answer="[1] 商品支持七天无理由退货。",
            sources=[_source(1, "商品支持七天无理由退货。")],
            citations={"valid": True, "cited": [1], "invalid": [], "uncited_sources": []},
            plan=[{"action": "retrieve", "tool": "knowledge_search", "query": "商品如何退货"}],
            steps=[{"step": 1, "action": "retrieve", "status": "OK"}],
            evidence={"sufficient": True, "coverage": 1.0},
            stop_reason="evidence_sufficient",
            answer_mode="extractive",
            evidence_level="EV-S",
            trace={"tool_calls": 1},
            degraded=False,
            warnings=[],
            as_dict=lambda: {
                "status": "PASS",
                "answer": "[1] 商品支持七天无理由退货。",
                "sources": [_source(1, "商品支持七天无理由退货。").model_dump()],
                "citations": {"valid": True, "cited": [1], "invalid": [], "uncited_sources": []},
                "plan": [{"action": "retrieve", "tool": "knowledge_search", "query": "商品如何退货"}],
                "steps": [{"step": 1, "action": "retrieve", "status": "OK"}],
                "evidence": {"sufficient": True, "coverage": 1.0},
                "stop_reason": "evidence_sufficient",
                "answer_mode": "extractive",
                "evidence_level": "EV-S",
                "trace": {"tool_calls": 1},
                "degraded": False,
                "warnings": [],
            },
        ),
    )
    response = client.post(
        "/api/agent/answer",
        json={"question": "商品如何退货？", "doc_ids": [ids.doc]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PASS"
    assert body["stop_reason"] == "evidence_sufficient"
    assert body["citations"]["valid"] is True
    assert body["sources"][0]["chunk_id"] == "chunk-1"


@pytest.mark.contract
def test_agent_endpoint_rejects_out_of_scope_kb(agent_api_env):
    client, ids = agent_api_env
    response = client.post(
        "/api/agent/answer",
        json={"question": "商品如何退货？", "kb_ids": [ids.kb2]},
    )
    assert response.status_code == 403


@pytest.mark.contract
def test_agent_endpoint_requires_authentication(agent_api_env):
    client, _ = agent_api_env
    app.dependency_overrides.pop(get_current_user, None)
    response = client.post("/api/agent/answer", json={"question": "商品如何退货？"})
    assert response.status_code == 401
