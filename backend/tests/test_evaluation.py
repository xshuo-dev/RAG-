"""P6 evaluation tests: dataset schema, metrics, runner, and regression gate."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.evaluation import metrics
from app.evaluation.runner import evaluate_dataset, run_gate, snapshot
from app.evaluation.schema import EvalDataset, dataset_sha256, load_dataset
from app.schemas.chat import SourceOut
from app.services.query_understanding import analyze_query
from app.services.rag_service import AdvancedRetrieval

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET = REPO_ROOT / "evaluation" / "datasets" / "ecommerce-policy-v1.json"


def test_versioned_dataset_loads_and_is_digestible():
    dataset = load_dataset(DATASET)
    assert dataset.dataset_id == "ecommerce-policy"
    assert dataset.version == "1.0.0"
    assert len(dataset.cases) == 11
    assert len(dataset_sha256(DATASET)) == 64
    snap = snapshot(DATASET)
    assert len(snap["code_commit"]) == 40 or snap["code_commit"] == "unknown"
    assert isinstance(snap["code_dirty"], bool)


def test_dataset_rejects_duplicate_ids():
    with pytest.raises(ValidationError):
        EvalDataset.model_validate(
            {
                "dataset_id": "x",
                "version": "1",
                "created_at": "2026-11-27",
                "cases": [
                    {"id": "a", "question": "q1", "evidence_groups": [["x"]]},
                    {"id": "a", "question": "q2", "evidence_groups": [["y"]]},
                ],
            }
        )


def test_dataset_rejects_answerable_case_without_evidence():
    with pytest.raises(ValidationError):
        EvalDataset.model_validate(
            {
                "dataset_id": "x",
                "version": "1",
                "created_at": "2026-11-27",
                "cases": [{"id": "a", "question": "q", "evidence_groups": []}],
            }
        )


def test_retrieval_metrics_known_values():
    relevance = [[1, 0, 1]]
    assert metrics.hit_rate_at_k(relevance, 3) == 1.0
    assert metrics.mrr_at_k(relevance, 3) == 1.0
    assert metrics.context_precision(relevance, 3) == pytest.approx(2 / 3)
    expected_ndcg = (1 + 1 / 2) / (1 + 1 / 1.584962500721156)
    assert metrics.ndcg_at_k(relevance, 3) == pytest.approx(expected_ndcg, rel=1e-5)

    second = [[0, 1, 0], [0, 0, 1]]
    assert metrics.hit_rate_at_k(second, 3) == 1.0
    assert metrics.mrr_at_k(second, 3) == pytest.approx((1 / 2 + 1 / 3) / 2)


def test_context_recall_and_group_matching_ignore_whitespace():
    texts = ["支持 7 天无理由退货"]
    groups = [["7天", "七天"], ["无理由"]]
    assert metrics.matches_all_groups(texts[0], groups) is True
    assert metrics.context_recall(texts, groups) == 1.0
    assert metrics.context_recall(["仅支持 7 天"], groups) == 0.5


def test_citation_metrics_support_and_recall():
    sources = [
        SimpleNamespace(text="支持 7 天无理由退货"),
        SimpleNamespace(text="满 99 元包邮"),
    ]
    groups = [["7 天", "7天"], ["无理由"]]
    result = metrics.citation_metrics("支持退货 [1]", sources, groups)
    assert result["valid"] is True
    assert result["citation_precision"] == 1.0
    assert result["citation_recall"] == 1.0

    bad = metrics.citation_metrics("引用不存在 [3]", sources, groups)
    assert bad["valid"] is False
    assert bad["invalid"] == [3]
    assert bad["citation_precision"] == 0.0
    assert bad["citation_recall"] == 0.0


def _fake_result(question: str, text: str) -> AdvancedRetrieval:
    source = SourceOut(doc_id=1, filename="policy.txt", text=text, score=0.9, chunk_id="c1", version_id=1)
    return AdvancedRetrieval(
        sources=[source],
        context=text,
        analysis=analyze_query(question),
        trace={"rerank_status": "lexical_configured"},
        degraded=False,
    )


def test_runner_aggregates_real_metric_contract(monkeypatch):
    dataset = EvalDataset.model_validate(
        {
            "dataset_id": "unit",
            "version": "1",
            "created_at": "2026-11-27",
            "cases": [
                {"id": "a", "question": "退货", "evidence_groups": [["7 天"], ["无理由"]]},
                {"id": "b", "question": "包邮", "evidence_groups": [["99 元"], ["包邮"]]},
            ],
        }
    )
    scope = SimpleNamespace(kb_ids=[1], version_ids=[1], resolved_doc_ids=[1])
    monkeypatch.setattr("app.evaluation.runner.resolve_retrieval_scope", lambda *_: scope)
    answers = {
        "退货": _fake_result("退货", "支持 7 天无理由退货"),
        "包邮": _fake_result("包邮", "满 99 元包邮"),
    }
    monkeypatch.setattr(
        "app.evaluation.runner.run_scoped_retrieval",
        lambda _scope, question, **__: answers[question],
    )

    report = evaluate_dataset(object(), object(), dataset, top_k=5)
    assert report["metrics"]["hit_rate_at_5"] == 1.0
    assert report["metrics"]["mrr_at_5"] == 1.0
    assert report["metrics"]["context_recall"] == 1.0
    assert len(report["per_case"]) == 2
    assert report["evidence_level"].startswith("EV-")


def test_regression_gate_blocks_lower_metrics():
    report = {"metrics": {"hit_rate_at_12": 0.8, "mrr_at_12": 0.7}}
    baseline = {
        "tolerance": 0.02,
        "metrics": {"hit_rate_at_12": 0.9, "mrr_at_12": 0.6},
    }
    gate = run_gate(report, baseline)
    assert gate["status"] == "FAIL"
    assert [item["metric"] for item in gate["violations"]] == ["hit_rate_at_12"]

    assert (
        run_gate({"metrics": {"hit_rate_at_12": 0.89, "mrr_at_12": 0.6}}, baseline)["status"]
        == "PASS"
    )
