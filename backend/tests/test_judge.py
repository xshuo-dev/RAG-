"""P17 LLM Judge 引擎测试。

覆盖：
- 指标目录与提示词版本
- 无凭据时真实 Judge 调用 BLOCKED，不伪造
- LLM 输出的 JSON 分数解析（受控桩，属集成测试，非真实云端调用）
- 与本地确定性指标严格区分
"""
import pytest

from app.core.config import settings
from app.evaluation.judge import JUDGE_METRICS, PROMPT_VERSION, judge_case, judge_metric


def test_judge_metric_catalog():
    expected = {
        "faithfulness",
        "hallucination",
        "answer_relevancy",
        "citation_accuracy",
        "context_precision",
        "context_recall",
    }
    assert set(JUDGE_METRICS) == expected
    for spec in JUDGE_METRICS.values():
        assert "prompt" in spec
        assert "score" in spec["prompt"]


def test_judge_blocked_without_credentials(monkeypatch):
    """无有效凭据时，真实 Judge 调用返回 BLOCKED，绝不伪造分数。"""
    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    res = judge_metric(
        "faithfulness",
        question="q",
        answer="a",
        context="c",
    )
    assert res.status == "BLOCKED"
    assert res.score is None


def test_judge_parses_score_from_llm_output(monkeypatch):
    """用受控桩模拟 LLM 输出，验证分数解析（集成测试，非真实调用）。"""
    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "test-key")
    monkeypatch.setattr(settings, "llm_model", "qwen-plus")

    def fake_complete_chat(messages, temperature=0.3, max_tokens=1024, stats=None, model=None):
        if stats is not None:
            stats.prompt_tokens = 10
            stats.completion_tokens = 5
            stats.total_tokens = 15
            stats.attempts = 1
            stats.finished = True
        return '```json\n{"score": 0.82, "reason": "基本忠实"}\n```'

    monkeypatch.setattr("app.evaluation.judge.complete_dashscope_chat", fake_complete_chat)
    res = judge_metric(
        "answer_relevancy",
        question="问题",
        answer="回答",
        context="上下文",
    )
    assert res.status == "PASS"
    assert res.score == 0.82
    assert res.reason == "基本忠实"
    assert res.total_tokens == 15
    assert res.attempts == 1


def test_judge_handles_unparseable_output(monkeypatch):
    """LLM 返回无法解析的内容时标记 FAIL，不编造分数。"""
    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "test-key")

    def fake_complete_chat(messages, temperature=0.3, max_tokens=1024, stats=None, model=None):
        return "这不是 JSON，模型没有按要求输出"

    monkeypatch.setattr("app.evaluation.judge.complete_dashscope_chat", fake_complete_chat)
    res = judge_metric("faithfulness", question="q", answer="a", context="c")
    assert res.status == "FAIL"
    assert res.score is None


def test_judge_case_aggregates_and_separates(monkeypatch):
    """judge_case 聚合各指标并给出整体状态，且与确定性指标分离。"""
    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    out = judge_case(question="q", answer="a", context="c", reference_answer="r")
    assert out["judge_status"] == "BLOCKED"
    assert set(out["judge_metrics"]) == set(JUDGE_METRICS)
    # 每个指标都记录了调用留痕
    assert len(out["judge_logs"]) == len(JUDGE_METRICS)
    for log in out["judge_logs"]:
        assert log["prompt_version"] == PROMPT_VERSION
        assert log["status"] == "BLOCKED"


def test_judge_unknown_metric_raises():
    with pytest.raises(ValueError):
        judge_metric("not_a_metric", question="q", answer="a", context="c")
