"""Bounded agentic RAG endpoint with explicit evidence and stop conditions."""
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agent.orchestrator import run_agent
from app.core.database import get_db
from app.core.rate_limit import agent_limiter
from app.core.security import get_current_user
from app.models.user import User
from app.observability.metrics import metrics
from app.observability.tracing import span
from app.schemas.chat import AgentAskRequest, AgentAskResponse
from app.services.embedding import ProviderBlocked
from app.services.retrieval import RetrievalScopeError, resolve_retrieval_scope

router = APIRouter(prefix="/api/agent", tags=["Agent"])


@router.post("/answer", response_model=AgentAskResponse)
def answer(
    body: AgentAskRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Plan, retrieve, assess evidence, and answer within the caller's scope."""
    question = body.question.strip()
    if not question:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "问题不能为空")
    if not agent_limiter.allow(str(user.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "请求过于频繁，请稍后再试")

    try:
        with span("agent.scope.resolve", kb_ids=body.kb_ids, doc_ids=body.doc_ids):
            scope = resolve_retrieval_scope(
                db,
                user,
                kb_ids=body.kb_ids,
                doc_ids=body.doc_ids,
            )
    except RetrievalScopeError as exc:
        metrics.increment("agent_scope_denied_total", {"status": str(exc.status_code)})
        raise HTTPException(exc.status_code, str(exc)) from exc

    started = time.perf_counter()
    try:
        with span("agent.run", scope_hash=scope.scope_hash):
            result = run_agent(
                db,
                scope,
                question,
                max_steps=body.max_steps,
                max_tool_calls=body.max_tool_calls,
            )
    except ProviderBlocked as exc:
        metrics.increment("agent_requests_total", {"result": "blocked"})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            {"status": "BLOCKED", "message": str(exc)},
        ) from exc
    except RuntimeError as exc:
        metrics.increment("agent_requests_total", {"result": "failure"})
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            {"status": "FAIL", "message": str(exc)[:300]},
        ) from exc
    except Exception as exc:  # noqa: BLE001 agent failures must remain explicit
        metrics.increment("agent_requests_total", {"result": "failure"})
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            {"status": "FAIL", "message": "Agent 执行失败"},
        ) from exc

    metrics.observe(
        "agent_duration_seconds",
        time.perf_counter() - started,
        {"status": result.status},
    )
    metrics.increment("agent_requests_total", {"result": "success", "status": result.status})
    metrics.increment("agent_tool_calls_total", value=result.trace["tool_calls"])
    return AgentAskResponse(**result.as_dict())
