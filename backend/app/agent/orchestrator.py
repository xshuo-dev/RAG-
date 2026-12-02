"""Bounded Agentic RAG loop: plan, tool calls, evidence checks, and stop rules."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.agent.answer import (
    NO_EVIDENCE_ANSWER,
    extractive_answer,
    llm_answer,
    resolve_answer_mode,
)
from app.agent.evidence import EvidenceAssessment, assess_evidence
from app.agent.graph_tool import GraphExpansionTool, entity_seeds_from_texts
from app.agent.planner import AgentPlan, HeuristicPlanner, PlannedAction
from app.agent.tools import DocumentOutlineTool, KnowledgeSearchTool
from app.core.config import settings
from app.observability.llm_usage import (
    record_generation_blocked,
    record_generation_failure,
    record_llm_stats,
)
from app.observability.metrics import metrics
from app.observability.tracing import span
from app.schemas.chat import SourceOut
from app.services.citations import validate_citations
from app.services.embedding import ProviderBlocked
from app.services.llm import LLMCallStats, active_llm_model
from app.services.provider_errors import ProviderHTTPError
from app.services.query_understanding import QueryAnalysis, analyze_query
from app.services.retrieval import RetrievalScope

LLM_BLOCKED_ANSWER = "LLM 答案生成已被阻塞：未配置有效凭据。"


@dataclass(slots=True)
class AgentResult:
    answer: str
    sources: list[SourceOut]
    citations: dict
    plan: list[dict]
    steps: list[dict]
    evidence: dict
    stop_reason: str
    status: str
    answer_mode: str
    evidence_level: str
    trace: dict
    degraded: bool = False
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "answer": self.answer,
            "sources": [source.model_dump() for source in self.sources],
            "citations": self.citations,
            "plan": self.plan,
            "steps": self.steps,
            "evidence": self.evidence,
            "stop_reason": self.stop_reason,
            "status": self.status,
            "answer_mode": self.answer_mode,
            "evidence_level": self.evidence_level,
            "trace": self.trace,
            "degraded": self.degraded,
            "warnings": self.warnings,
        }


def _plan_dict(plan: AgentPlan) -> list[dict]:
    return [
        {
            "action": step.action,
            "tool": step.tool,
            "query": step.query,
            "reason": step.reason,
        }
        for step in plan.steps
    ]


def _merge_sources(current: list[SourceOut], incoming: list[SourceOut]) -> tuple[list[SourceOut], int]:
    seen: dict[str, SourceOut] = {}
    order: list[str] = []
    for source in current:
        key = source.chunk_id or source.text[:80]
        seen[key] = source
        order.append(key)
    added = 0
    for source in incoming:
        key = source.chunk_id or source.text[:80]
        existing = seen.get(key)
        if existing is None:
            seen[key] = source
            order.append(key)
            added += 1
        elif source.score > existing.score:
            seen[key] = source
    return [seen[key] for key in order], added


def _next_action(
    plan: AgentPlan,
    attempted_queries: set[str],
    outline_done: bool,
) -> PlannedAction | None:
    for action in plan.steps:
        if action.action == "retrieve" and action.query in attempted_queries:
            continue
        if action.action == "outline" and outline_done:
            continue
        return action
    return None


def _refine_actions(
    analysis: QueryAnalysis,
    evidence: EvidenceAssessment,
    attempted_queries: set[str],
    limit: int,
) -> list[PlannedAction]:
    """证据驱动下一步：针对未覆盖子查询生成补充检索动作。

    仅在静态计划耗尽、证据不足时调用。为每个未覆盖子查询生成一个尚未尝试的
    查询：优先原句，其次原句+同义词扩展；两者都已尝试则跳过，避免重复检索。
    """
    additions: list[PlannedAction] = []
    expansions = " ".join(analysis.expansions)
    for subquery in evidence.uncovered_subqueries:
        candidates: list[str] = []
        if subquery not in attempted_queries:
            candidates.append(subquery)
        if expansions:
            combined = f"{subquery} {expansions}".strip()
            if combined not in attempted_queries:
                candidates.append(combined)
        for candidate in candidates:
            additions.append(
                PlannedAction(
                    action="retrieve",
                    tool="knowledge_search",
                    query=candidate,
                    reason="evidence_gap_refine",
                )
            )
            break
        if len(additions) >= limit:
            break
    return additions


def _assess(
    analysis: QueryAnalysis,
    sources: list[SourceOut],
) -> EvidenceAssessment:
    return assess_evidence(
        analysis.subqueries,
        sources,
        min_overlap=settings.agent_min_overlap,
        required_coverage=settings.agent_min_coverage,
        min_sources=settings.agent_min_evidence,
    )


def run_agent(
    db: Session,
    scope: RetrievalScope,
    question: str,
    *,
    max_steps: int | None = None,
    max_tool_calls: int | None = None,
    timeout_seconds: float | None = None,
) -> AgentResult:
    analysis = analyze_query(question)
    planner = HeuristicPlanner() if settings.agent_planner == "heuristic" else HeuristicPlanner()
    plan = planner.plan(analysis)
    max_steps = max_steps or settings.agent_max_steps
    max_tool_calls = max_tool_calls or settings.agent_max_tool_calls
    timeout = timeout_seconds or settings.agent_timeout_seconds

    steps: list[dict] = []
    sources: list[SourceOut] = []
    attempted: set[str] = set()
    outline_done = False
    graph_done = False
    tool_calls = 0
    refinements = 0
    degraded = False
    warnings: list[str] = []
    stop_reason = ""
    evidence = _assess(analysis, sources)
    started = time.monotonic()

    for step_index in range(1, max_steps + 1):
        if time.monotonic() - started > timeout:
            stop_reason = "timeout"
            break
        action = _next_action(plan, attempted, outline_done)
        if action is None:
            # 静态计划耗尽：若证据不足且仍有预算，按证据缺口补充检索（多轮）。
            if (
                not evidence.sufficient
                and evidence.uncovered_subqueries
                and refinements < settings.agent_max_refinements
                and tool_calls < max_tool_calls
                and time.monotonic() - started <= timeout
            ):
                extra = _refine_actions(
                    analysis,
                    evidence,
                    attempted,
                    settings.agent_max_refinements - refinements,
                )
                if extra:
                    plan.steps.extend(extra)
                    refinements += len(extra)
                    action = _next_action(plan, attempted, outline_done)
            if action is None:
                stop_reason = "plan_exhausted"
                break
        if tool_calls >= max_tool_calls:
            stop_reason = "max_tool_calls"
            break

        step_started = time.monotonic()
        if action.action == "retrieve":
            attempted.add(action.query)
            tool_calls += 1
            with span(
                "agent.tool.retrieve",
                tool="knowledge_search",
                query=action.query,
                reason=action.reason,
            ):
                result = KnowledgeSearchTool(scope).run(action.query)
            sources, added = _merge_sources(sources, result.sources)
            degraded = degraded or result.degraded
            warnings.extend(warning for warning in result.warnings if warning not in warnings)
            evidence = _assess(analysis, sources)
            if (
                not graph_done
                and result.sources
                and settings.graph_enabled
                and not scope.empty
            ):
                graph_done = True
                seeds = entity_seeds_from_texts([source.text for source in result.sources])
                with span(
                    "agent.tool.graph_expand",
                    tool=GraphExpansionTool.name,
                    seeds=len(seeds),
                    query=action.query,
                ):
                    graph = GraphExpansionTool(db, scope).run(seeds)
                merged, graph_added = _merge_sources(sources, graph.sources)
                if graph_added:
                    sources = merged
                    evidence = _assess(analysis, sources)
                degraded = degraded or graph.degraded
                warnings.extend(warning for warning in graph.warnings if warning not in warnings)
                steps.append(
                    {
                        "step": step_index,
                        "action": "graph_expand",
                        "tool": GraphExpansionTool.name,
                        "query": action.query,
                        "entities": len(graph.entities),
                        "relations": len(graph.relations),
                        "hops": graph.hops,
                        "new_chunks": graph_added,
                        "degraded": graph.degraded,
                        "status": "OK",
                    }
                )
            steps.append(
                {
                    "step": step_index,
                    "action": "retrieve",
                    "tool": result.tool,
                    "query": action.query,
                    "reason": action.reason,
                    "returned": len(result.sources),
                    "new_chunks": added,
                    "duration_ms": round((time.monotonic() - step_started) * 1000, 3),
                    "evidence_coverage": round(evidence.coverage, 4),
                    "degraded": result.degraded,
                    "status": "OK",
                }
            )
            if evidence.sufficient:
                stop_reason = "evidence_sufficient"
                break
        else:
            outline_done = True
            tool_calls += 1
            with span("agent.tool.outline", tool="document_outline"):
                result = DocumentOutlineTool(db, scope).run(action.query)
            steps.append(
                {
                    "step": step_index,
                    "action": "outline",
                    "tool": result.tool,
                    "reason": action.reason,
                    "documents": len(result.output.get("documents", [])),
                    "duration_ms": round((time.monotonic() - step_started) * 1000, 3),
                    "status": "OK",
                }
            )
    else:
        stop_reason = "max_steps"

    if not stop_reason:
        stop_reason = "insufficient_evidence"
    evidence = _assess(analysis, sources)
    if evidence.sufficient and stop_reason in {"plan_exhausted", "max_steps"}:
        stop_reason = "evidence_sufficient"

    mode = resolve_answer_mode()
    status = "PARTIAL"
    answer = ""
    llm_stats = LLMCallStats(provider=settings.llm_provider, model=active_llm_model())
    llm_attempted = False
    if not sources or evidence.coverage == 0:
        answer = NO_EVIDENCE_ANSWER
        status = "PASS" if stop_reason == "insufficient_evidence" else "PARTIAL"
        if stop_reason == "plan_exhausted":
            stop_reason = "insufficient_evidence"
    elif mode == "extractive":
        answer = extractive_answer(question, analysis.subqueries, sources)
        status = "PASS" if evidence.sufficient and answer != NO_EVIDENCE_ANSWER else "PARTIAL"
    else:
        llm_attempted = True
        try:
            with span("agent.llm.answer", provider=settings.llm_provider) as llm_span:
                answer = llm_answer(question, sources, stats=llm_stats)
            if llm_span is not None:
                llm_span.attributes.update(
                    {
                        "model": llm_stats.model,
                        "attempts": llm_stats.attempts,
                        "prompt_tokens": llm_stats.prompt_tokens,
                        "completion_tokens": llm_stats.completion_tokens,
                        "total_tokens": llm_stats.total_tokens,
                        "degraded": llm_stats.degraded,
                        "finished": llm_stats.finished,
                    }
                )
            metrics.increment(
                "llm_requests_total",
                {"result": "success", "degraded": str(llm_stats.degraded).lower(), "source": "agent"},
            )
            if llm_stats.latency_ms:
                metrics.observe("llm_latency_seconds", llm_stats.latency_ms / 1000.0)
            record_llm_stats(llm_stats, "agent")
            status = "PASS" if evidence.sufficient and answer else "PARTIAL"
        except ProviderBlocked as exc:
            metrics.increment("llm_requests_total", {"result": "blocked", "source": "agent"})
            record_generation_blocked("agent")
            status = "BLOCKED"
            stop_reason = "llm_blocked"
            answer = LLM_BLOCKED_ANSWER
            warnings.append(str(exc))
        except ProviderHTTPError as exc:
            # 外部 Provider 返回非 2xx（401/402/429/5xx）属于外部依赖阻塞，不是业务失败。
            metrics.increment(
                "llm_requests_total",
                {"result": "blocked", "code": exc.message, "source": "agent"},
            )
            record_generation_blocked("agent")
            status = "BLOCKED"
            stop_reason = "llm_blocked"
            answer = LLM_BLOCKED_ANSWER
            warnings.append(str(exc))
        except Exception as exc:  # noqa: BLE001 provider failures must be explicit
            metrics.increment(
                "llm_requests_total",
                {
                    "result": "failure",
                    "code": getattr(exc, "code", None) or getattr(exc, "message", None) or type(exc).__name__,
                    "source": "agent",
                },
            )
            record_generation_failure(
                "agent",
                getattr(exc, "code", None) or getattr(exc, "message", None) or type(exc).__name__,
            )
            status = "FAIL"
            stop_reason = "answer_provider_error"
            warnings.append(f"{type(exc).__name__}: {exc}"[:300])

    citations = validate_citations(answer, len(sources)).as_dict()
    if status == "PASS" and answer and answer != NO_EVIDENCE_ANSWER and not citations["valid"]:
        status = "PARTIAL"
        warnings.append("回答未通过引用校验")

    elapsed_ms = round((time.monotonic() - started) * 1000, 3)
    trace = {
        "agent": {
            "planner": planner.name,
            "answer_mode": mode,
            "max_steps": max_steps,
            "max_tool_calls": max_tool_calls,
            "timeout_seconds": timeout,
        },
        "stop_reason": stop_reason,
        "steps": len(steps),
        "tool_calls": tool_calls,
        "refinements": refinements,
        "elapsed_ms": elapsed_ms,
        "evidence": evidence.as_dict(),
        "llm": {**llm_stats.as_dict(), "attempted": llm_attempted},
        "scope": {
            "kb_ids": scope.kb_ids,
            "version_ids": scope.version_ids,
            "resolved_doc_ids": scope.resolved_doc_ids,
        },
    }
    return AgentResult(
        answer=answer,
        sources=sources,
        citations=citations,
        plan=_plan_dict(plan),
        steps=steps,
        evidence=evidence.as_dict(),
        stop_reason=stop_reason,
        status=status,
        answer_mode=mode,
        evidence_level="EV-S" if mode == "extractive" else "EV-R",
        trace=trace,
        degraded=degraded,
        warnings=warnings,
    )

