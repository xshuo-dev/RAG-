"""Run a versioned retrieval evaluation and evaluate a regression gate."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.core.milvus import init_collections
from app.evaluation.judge import judge_case
from app.evaluation.metrics import (
    aggregate,
    context_precision,
    context_recall,
    hit_rate_at_k,
    matches_all_groups,
    mrr_at_k,
    ndcg_at_k,
)
from app.evaluation.schema import EvalDataset, dataset_sha256, load_dataset
from app.models.user import User
from app.services.embedding import ProviderBlocked, embedding_profile
from app.services.llm import LLMCallStats, build_messages, llm_credential_configured, stream_chat
from app.services.rag_service import SYSTEM_PROMPT, build_prompt
from app.services.retrieval import resolve_retrieval_scope, run_scoped_retrieval

# 只依赖检索上下文的 Judge 指标（不需要模型回答）。
CONTEXT_JUDGE_METRICS = ("context_precision", "context_recall")
# 必须基于真实模型回答才能评分的指标；没有回答时只能如实 BLOCKED。
ANSWER_JUDGE_METRICS = ("faithfulness", "answer_relevancy", "citation_accuracy")

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = REPO_ROOT / "evaluation" / "datasets" / "ecommerce-policy-v1.json"
DEFAULT_BASELINE = REPO_ROOT / "evaluation" / "baselines" / "retrieval-baseline-v1.json"


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:  # noqa: BLE001 snapshot must not fail the run
        return "unknown"


def _code_dirty() -> bool:
    try:
        status = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return bool(status.strip())
    except Exception:  # noqa: BLE001
        return True


def snapshot(dataset_path: Path) -> dict:
    return {
        "code_commit": _git_commit(),
        "code_dirty": _code_dirty(),
        "app_version": settings.app_version,
        "config_environment": settings.app_env,
        "dataset_sha256": dataset_sha256(dataset_path),
        "embedding_provider": settings.embedding_provider,
        "embedding_profile": embedding_profile(),
        "rerank_provider": settings.rerank_provider,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "index_collection": settings.index_collection,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:16],
    }


def _generate_answer(question: str, context: str) -> tuple[str, str]:
    """Generate a real answer for Judge scoring.

    Returns ``(answer, status)`` where status is ``"PASS"`` or ``"BLOCKED"``.
    Never fabricates an answer: without credentials the caller must mark the
    answer-dependent Judge metrics as BLOCKED instead of scoring the context.
    """
    if not llm_credential_configured():
        return "", "BLOCKED"
    try:
        messages = build_messages(SYSTEM_PROMPT, [], build_prompt(context, question))
        chunks = list(stream_chat(messages, stats=LLMCallStats()))
    except (ProviderBlocked, RuntimeError):
        return "", "BLOCKED"
    except Exception:  # noqa: BLE001 provider failures must stay visible as BLOCKED
        return "", "BLOCKED"
    answer = "".join(chunks).strip()
    return (answer, "PASS") if answer else ("", "BLOCKED")


def evaluate_dataset(
    db: Session,
    user: User,
    dataset: EvalDataset,
    *,
    top_k: int = 10,
    rerank_top_n: int = 6,
    with_judge: bool = False,
    progress_cb=None,
) -> dict:
    scope = resolve_retrieval_scope(db, user)
    per_case: list[dict] = []
    relevance: list[list[int]] = []
    recalls: list[float] = []
    latencies: list[float] = []
    rerank_statuses: set[str] = set()
    degraded_any = False
    judge_scores: dict[str, list[float]] = {}
    judge_statuses: set[str] = set()

    total_cases = len(dataset.cases)
    for case_index, case in enumerate(dataset.cases, start=1):
        if progress_cb is not None:
            progress_cb(case_index - 1, total_cases)
        started = time.perf_counter()
        result = run_scoped_retrieval(
            scope,
            case.question,
            top_k=top_k,
            rerank_top_n=rerank_top_n,
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        latencies.append(latency_ms)
        rerank_statuses.add(str(result.trace.get("rerank_status", "none")))
        degraded_any = degraded_any or result.degraded
        texts = [source.text for source in result.sources]
        if case.should_refuse:
            per_case.append(
                {
                    "id": case.id,
                    "question": case.question,
                    "should_refuse": True,
                    "returned": len(texts),
                    "latency_ms": latency_ms,
                    "status": "NOT VERIFIED",
                    "reason": "缺少证据充分性阈值，当前检索总会返回候选块",
                }
            )
            continue

        ranks = [1 if matches_all_groups(text, case.evidence_groups) else 0 for text in texts]
        relevance.append(ranks)
        recall = context_recall(texts, case.evidence_groups)
        recalls.append(recall)
        case_entry = {
            "id": case.id,
            "question": case.question,
            "category": case.category,
            "returned": len(texts),
            "first_relevant_rank": next(
                (index + 1 for index, value in enumerate(ranks) if value),
                None,
            ),
            "context_recall": round(recall, 4),
            "latency_ms": latency_ms,
        }
        if with_judge:
            context = "\n\n".join(texts)
            judge_out: dict = {"judge_metrics": {}, "judge_logs": [], "judge_status": "BLOCKED"}
            if context:
                judge_out = judge_case(
                    question=case.question,
                    answer="",
                    context=context,
                    reference_answer=case.reference_answer,
                    metrics=list(CONTEXT_JUDGE_METRICS),
                )
            answer_text, answer_status = _generate_answer(case.question, context) if context else ("", "BLOCKED")
            case_entry["answer"] = answer_text
            case_entry["answer_status"] = answer_status
            if answer_status == "PASS":
                answer_judge = judge_case(
                    question=case.question,
                    answer=answer_text,
                    context=context,
                    reference_answer=case.reference_answer,
                    metrics=list(ANSWER_JUDGE_METRICS),
                )
                judge_out["judge_metrics"].update(answer_judge["judge_metrics"])
                judge_out["judge_logs"].extend(answer_judge["judge_logs"])
                statuses = [
                    judge_out["judge_metrics"][metric]["status"]
                    for metric in judge_out["judge_metrics"]
                ]
                judge_out["judge_status"] = (
                    "PASS" if statuses and all(s == "PASS" for s in statuses) else "PARTIAL"
                )
            else:
                for metric in ANSWER_JUDGE_METRICS:
                    judge_out["judge_metrics"][metric] = {
                        "metric": metric,
                        "score": None,
                        "reason": "缺少真实模型回答，无法评分",
                        "status": "BLOCKED",
                        "error_code": "answer_blocked",
                        "latency_ms": 0.0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "attempts": 0,
                    }
                if judge_out["judge_status"] == "BLOCKED":
                    judge_out["judge_status"] = "PARTIAL"
            case_entry["judge"] = judge_out
            judge_statuses.add(judge_out["judge_status"])
            for metric, mres in judge_out["judge_metrics"].items():
                if mres["score"] is not None:
                    judge_scores.setdefault(metric, []).append(mres["score"])
        per_case.append(case_entry)
        if progress_cb is not None:
            progress_cb(case_index, total_cases)

    metrics = {
        f"hit_rate_at_{top_k}": round(hit_rate_at_k(relevance, top_k), 4),
        f"mrr_at_{top_k}": round(mrr_at_k(relevance, top_k), 4),
        f"ndcg_at_{top_k}": round(ndcg_at_k(relevance, top_k), 4),
        f"context_precision_at_{top_k}": round(context_precision(relevance, top_k), 4),
        "context_recall": aggregate(recalls),
        "case_latency_ms_median": round(sorted(latencies)[len(latencies) // 2], 2) if latencies else 0.0,
    }
    # Judge 指标单独聚合，与确定性检索指标严格区分
    judge_metrics = {
        metric: round(sum(values) / len(values), 4)
        for metric, values in judge_scores.items()
    }
    return {
        "run_id": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "version": dataset.version,
            "case_count": len(dataset.cases),
        },
        "scope": {
            "kb_ids": scope.kb_ids,
            "version_ids": scope.version_ids,
            "resolved_doc_ids": scope.resolved_doc_ids,
        },
        "metrics": metrics,
        "judge_metrics": judge_metrics,
        "per_case": per_case,
        "degraded": degraded_any,
        "rerank_statuses": sorted(rerank_statuses),
        "evidence_level": "EV-S (local_hash embedding)" if settings.embedding_provider == "local_hash" else "EV-I",
        "answer_quality_status": _judge_overall_status(judge_statuses, judge_metrics),
    }


def _judge_overall_status(judge_statuses: set[str], judge_metrics: dict[str, float]) -> str:
    """根据真实 Judge 调用结果给出整体状态，绝不在无调用时伪装 PASS。"""
    if not judge_metrics:
        return "BLOCKED" if not settings.dashscope_api_key else "NOT VERIFIED"
    if judge_statuses == {"PASS"}:
        return "PASS"
    if judge_statuses == {"BLOCKED"}:
        return "BLOCKED"
    return "PARTIAL"


def run_gate(report: dict, baseline: dict) -> dict:
    tolerance = float(baseline.get("tolerance", 0.0))
    violations: list[dict] = []
    for name, minimum in baseline.get("metrics", {}).items():
        actual = report["metrics"].get(name)
        if actual is None:
            violations.append({"metric": name, "actual": None, "minimum": minimum, "reason": "missing metric"})
            continue
        if float(actual) + tolerance < float(minimum):
            violations.append(
                {
                    "metric": name,
                    "actual": actual,
                    "minimum": minimum,
                    "reason": "below baseline",
                }
            )
    return {"status": "PASS" if not violations else "FAIL", "violations": violations}


def run(
    dataset_path: str | Path = DEFAULT_DATASET,
    *,
    baseline_path: str | Path | None = None,
    out_path: str | Path | None = None,
    top_k: int | None = None,
    user_id: int | None = None,
) -> dict:
    dataset = load_dataset(dataset_path)
    init_db()
    init_collections()
    with SessionLocal() as db:
        if user_id is not None:
            user = db.get(User, user_id)
        else:
            user = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
        if user is None:
            raise RuntimeError("评测需要至少一个 admin 用户")
        report = evaluate_dataset(
            db,
            user,
            dataset,
            top_k=top_k or settings.retrieve_top_k,
        )
    report["snapshot"] = snapshot(Path(dataset_path))
    if baseline_path is not None:
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
        report["gate"] = run_gate(report, baseline)
        report["baseline"] = {
            "path": str(baseline_path),
            "id": baseline.get("baseline_id"),
            "dataset_version": baseline.get("dataset_version"),
        }
    if out_path is not None:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RAG retrieval evaluation")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--out", default="")
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--user-id", type=int, default=None)
    args = parser.parse_args()
    report = run(
        args.dataset,
        baseline_path=args.baseline or None,
        out_path=args.out or None,
        top_k=args.top_k,
        user_id=args.user_id,
    )
    print(json.dumps({k: report[k] for k in ("dataset", "scope", "metrics")}, ensure_ascii=False, indent=2))
    if "gate" in report:
        print("gate:", report["gate"]["status"])
        for violation in report["gate"]["violations"]:
            print("  violation:", violation)
    if report.get("answer_quality_status") == "BLOCKED":
        print("answer_quality: BLOCKED (no real LLM credentials)")


if __name__ == "__main__":
    main()
