"""Heuristic planner. LLM planning is a separate, credential-gated provider."""
from __future__ import annotations

from dataclasses import dataclass

from app.services.query_understanding import QueryAnalysis


@dataclass(slots=True)
class PlannedAction:
    action: str
    tool: str = ""
    query: str = ""
    reason: str = ""


@dataclass(slots=True)
class AgentPlan:
    steps: list[PlannedAction]
    strategy: str = "heuristic"


class HeuristicPlanner:
    name = "heuristic"

    def plan(self, analysis: QueryAnalysis) -> AgentPlan:
        steps: list[PlannedAction] = [
            PlannedAction(
                action="retrieve",
                tool="knowledge_search",
                query=analysis.normalized,
                reason="primary_question",
            )
        ]
        for subquery in analysis.subqueries:
            if subquery != analysis.normalized:
                steps.append(
                    PlannedAction(
                        action="retrieve",
                        tool="knowledge_search",
                        query=subquery,
                        reason="decomposed_subquery",
                    )
                )
        if any(term in analysis.normalized for term in ("目录", "章节", "结构", "有哪些部分")):
            steps.append(
                PlannedAction(
                    action="outline",
                    tool="document_outline",
                    reason="structure_question",
                )
            )
        if analysis.expansions:
            steps.append(
                PlannedAction(
                    action="retrieve",
                    tool="knowledge_search",
                    query=f"{analysis.normalized} {' '.join(analysis.expansions)}",
                    reason="synonym_expansion",
                )
            )
        return AgentPlan(steps=steps, strategy=self.name)

