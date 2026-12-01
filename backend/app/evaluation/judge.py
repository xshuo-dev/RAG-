"""P17 LLM Judge 评估引擎。

用真实 LLM 对评估样本的「答案质量」类指标打分，与本地确定性检索指标严格区分。

指标（均为 Judge 计算，需真实 LLM）：
- faithfulness      回答是否忠实于检索上下文（不编造）
- hallucination     回答是否包含上下文外的虚构（分越高越无虚构）
- answer_relevancy  回答是否切题
- citation_accuracy  引用是否准确、有上下文支撑
- context_precision  检索上下文中相关块的比例（Judge 口径）
- context_recall     上下文是否覆盖参考答案要点（Judge 口径）

设计约束：
- 提示词带版本号，输入/输出与延迟/Token 全程记录，可审计、可回放。
- 复用 LLM 层的重试与 Token 统计，不伪造调用。
- 无有效凭据时返回 BLOCKED，绝不用本地规则冒充 Judge 结果。
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from app.core.config import settings
from app.observability.metrics import metrics
from app.services.embedding import ProviderBlocked
from app.services.llm import LLMCallStats, complete_dashscope_chat
from app.services.provider_errors import ProviderHTTPError, ProviderStreamError

PROMPT_VERSION = "judge-v1.0"

# 各指标的评估维度与提示词。score 为 0~1，越高越好（hallucination 同样：越高代表越少虚构）。
JUDGE_METRICS: dict[str, dict] = {
    "faithfulness": {
        "title": "忠实性",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【回答】是否忠实于【检索上下文】，"
            "即回答中的事实是否都来自上下文，没有凭空编造或篡改。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "完全忠实得 1.0，明显编造得 0.0。"
        ),
    },
    "hallucination": {
        "title": "幻觉抑制",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【回答】中是否存在【检索上下文】没有依据的虚构内容。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "完全没有虚构得 1.0，大量虚构得 0.0。"
        ),
    },
    "answer_relevancy": {
        "title": "答案相关性",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【回答】是否切题、有效回应【问题】。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "完全切题得 1.0，完全无关得 0.0。"
        ),
    },
    "citation_accuracy": {
        "title": "引用准确性",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【回答】中的引用/论断是否都能在【检索上下文】中找到支撑。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "引用全部准确得 1.0，引用大多无支撑得 0.0。"
        ),
    },
    "context_precision": {
        "title": "上下文精确率(Judge)",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【检索上下文】中与【问题】真正相关的片段占比。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "全部相关得 1.0，大多无关得 0.0。"
        ),
    },
    "context_recall": {
        "title": "上下文召回率(Judge)",
        "prompt": (
            "你是严谨的 RAG 评估专家。请判断【检索上下文】是否覆盖了【参考答案】的关键要点。\n"
            "只输出 JSON：{\"score\": 0到1的小数, \"reason\": \"简短中文理由\"}\n"
            "完整覆盖得 1.0，几乎未覆盖得 0.0。"
        ),
    },
}

_JSON_PATTERN = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class JudgeResult:
    metric: str
    score: float | None = None
    reason: str = ""
    status: str = "NOT VERIFIED"
    error_code: str = ""
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    attempts: int = 0

    def as_dict(self) -> dict:
        return {
            "metric": self.metric,
            "score": self.score,
            "reason": self.reason,
            "status": self.status,
            "error_code": self.error_code,
            "latency_ms": round(self.latency_ms, 3),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "attempts": self.attempts,
        }


@dataclass
class JudgeCallLog:
    """单次 Judge 调用的输入/输出留痕，便于审计与回放（不含密钥）。"""

    metric: str
    prompt_version: str = PROMPT_VERSION
    model: str = ""
    input_chars: int = 0
    output_chars: int = 0
    latency_ms: float = 0.0
    total_tokens: int = 0
    status: str = "NOT VERIFIED"
    error_code: str = ""

    def as_dict(self) -> dict:
        return {
            "metric": self.metric,
            "prompt_version": self.prompt_version,
            "model": self.model,
            "input_chars": self.input_chars,
            "output_chars": self.output_chars,
            "latency_ms": round(self.latency_ms, 3),
            "total_tokens": self.total_tokens,
            "status": self.status,
            "error_code": self.error_code,
        }


def _ensure_credentials() -> None:
    # Judge 固定使用 DashScope，与 LLM_PROVIDER 解耦：切换到 DeepSeek 不影响评估。
    if not settings.dashscope_api_key:
        raise ProviderBlocked("judge", "DASHSCOPE_API_KEY 未配置，Judge 指标不可用")


def _extract_score(text: str) -> tuple[float | None, str]:
    """从 LLM 输出中稳健提取 JSON 分数，兼容被代码块包裹的情况。"""
    match = _JSON_PATTERN.search(text or "")
    if not match:
        return None, "未返回可解析的 JSON"
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None, "JSON 解析失败"
    score = obj.get("score")
    if not isinstance(score, (int, float)):
        return None, "缺少数值型 score"
    clamped = max(0.0, min(1.0, float(score)))
    return round(clamped, 4), str(obj.get("reason", "") or "")


def judge_metric(
    metric: str,
    *,
    question: str,
    answer: str,
    context: str,
    reference_answer: str = "",
) -> JudgeResult:
    """对单个指标执行一次真实 LLM Judge 调用，返回分数与留痕。"""
    if metric not in JUDGE_METRICS:
        raise ValueError(f"未知 Judge 指标: {metric}")
    result = JudgeResult(metric=metric)
    log = JudgeCallLog(metric=metric, model=settings.judge_model)
    try:
        _ensure_credentials()
    except ProviderBlocked as exc:
        result.status = "BLOCKED"
        result.error_code = exc.provider
        log.status = "BLOCKED"
        log.error_code = exc.provider
        return result

    spec = JUDGE_METRICS[metric]
    parts = [spec["prompt"], f"【问题】\n{question}", f"【检索上下文】\n{context}"]
    if metric == "context_recall":
        parts.append(f"【参考答案】\n{reference_answer or '(无)'}")
    if answer:
        parts.append(f"【回答】\n{answer}")
    payload = "\n\n".join(parts)
    log.input_chars = len(payload)

    stats = LLMCallStats()
    started = time.perf_counter()
    try:
        raw = complete_dashscope_chat(
            [{"role": "user", "content": payload}],
            temperature=0.0,
            max_tokens=256,
            stats=stats,
            model=settings.judge_model,
        )
    except ProviderHTTPError as exc:
        metrics.increment("llm_requests_total", {"result": "failure", "code": exc.message, "source": "judge"})
        result.status = "FAIL"
        result.error_code = exc.message
        log.status = "FAIL"
        log.error_code = exc.message
    except ProviderStreamError as exc:
        metrics.increment("llm_requests_total", {"result": "failure", "code": exc.code, "source": "judge"})
        result.status = "FAIL"
        result.error_code = exc.code
        log.status = "FAIL"
        log.error_code = exc.code
    except (ProviderBlocked, ValueError):
        metrics.increment("llm_requests_total", {"result": "blocked", "source": "judge"})
        result.status = "BLOCKED"
        result.error_code = "provider_blocked"
        log.status = "BLOCKED"
        log.error_code = "provider_blocked"
    else:
        latency_ms = (time.perf_counter() - started) * 1000.0
        score, reason = _extract_score(raw)
        result.latency_ms = latency_ms
        result.reason = reason
        result.prompt_tokens = stats.prompt_tokens
        result.completion_tokens = stats.completion_tokens
        result.total_tokens = stats.total_tokens
        result.attempts = stats.attempts
        log.latency_ms = latency_ms
        log.output_chars = len(raw)
        log.total_tokens = stats.total_tokens
        metrics.increment("llm_requests_total", {"result": "success", "source": "judge"})
        if stats.total_tokens:
            metrics.increment("llm_tokens_total", {"model": stats.model}, value=stats.total_tokens)
        metrics.increment(
            "llm_cost_total",
            {"model": stats.model or "unknown", "status": stats.cost_status},
            value=stats.estimated_cost or 0.0,
        )
        if score is None:
            result.status = "FAIL"
            result.error_code = reason
            log.status = "FAIL"
            log.error_code = reason
        else:
            result.score = score
            result.status = "PASS"
            log.status = "PASS"
    result.latency_ms = result.latency_ms or (time.perf_counter() - started) * 1000.0
    return result


def judge_case(
    *,
    question: str,
    answer: str,
    context: str,
    reference_answer: str = "",
    metrics: list[str] | None = None,
) -> dict:
    """对单个评估样本计算一组 Judge 指标，返回结果与调用留痕。"""
    targets = metrics or list(JUDGE_METRICS)
    results: dict[str, dict] = {}
    logs: list[dict] = []
    judge_blocked = False
    for metric in targets:
        res = judge_metric(
            metric,
            question=question,
            answer=answer,
            context=context,
            reference_answer=reference_answer,
        )
        results[metric] = res.as_dict()
        log = JudgeCallLog(metric=metric, model=settings.judge_model)
        log.status = res.status
        log.error_code = res.error_code
        log.latency_ms = res.latency_ms
        log.total_tokens = res.total_tokens
        logs.append(log.as_dict())
        if res.status == "BLOCKED":
            judge_blocked = True
    return {
        "judge_metrics": results,
        "judge_logs": logs,
        "judge_status": "BLOCKED" if judge_blocked and all(
            results[m]["status"] == "BLOCKED" for m in results
        ) else ("PASS" if all(results[m]["status"] == "PASS" for m in results) else "PARTIAL"),
    }
