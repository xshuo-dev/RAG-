"""P19 检索基准与多策略对比测试。

在隔离 Milvus 集合上用真实样本语料跑 dense/sparse/hybrid/weighted/hybrid_rerank
对比，验证基准产出确定性指标，不触碰生产数据。
"""
from pathlib import Path

import pytest

from app.core.config import settings
from app.evaluation.retrieval_benchmark import STRATEGIES, run_benchmark

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET = REPO_ROOT / "evaluation" / "datasets" / "retrieval-benchmark-v1.json"
SAMPLES = REPO_ROOT / "backend" / "data" / "samples"


@pytest.fixture()
def isolated_milvus(tmp_path, monkeypatch):
    """把 Milvus 库指向临时路径，隔离真实数据。"""
    monkeypatch.setattr(settings, "milvus_db_path", str(tmp_path / "bench.db"))
    yield


def test_benchmark_runs_all_strategies(isolated_milvus):
    report = run_benchmark(
        DATASET,
        SAMPLES,
        collection="bench_chunks",
        top_k=10,
        candidate_k=24,
    )
    assert report["index"]["chunk_count"] > 0
    assert report["dataset"]["case_count"] == 13
    assert set(report["metrics"]) == set(STRATEGIES)
    for strategy in STRATEGIES:
        metrics = report["metrics"][strategy]
        for key in ("hit_rate_at_10", "mrr_at_10", "ndcg_at_10", "context_precision_at_10", "context_recall"):
            assert key in metrics
            assert 0.0 <= metrics[key] <= 1.0


def test_benchmark_covers_categories(isolated_milvus):
    report = run_benchmark(DATASET, SAMPLES, collection="bench_chunks_cat", top_k=10)
    categories = {case["category"] for case in report["per_case"]}
    assert {"simple", "multi_condition", "cross_doc", "multi_hop", "no_answer"} <= categories
    # no_answer 用例标记为 should_refuse，不参与指标计算
    refuse = next(c for c in report["per_case"] if c["id"] == "no-answer-quantum")
    assert refuse["should_refuse"] is True