"""Scoped retrieval search endpoint (no LLM generation)."""
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import retrieval_limiter
from app.core.security import get_current_user
from app.models.user import User
from app.observability.metrics import metrics
from app.observability.tracing import span
from app.schemas.chat import RetrievalSearchRequest, RetrievalSearchResponse
from app.services.embedding import ProviderBlocked
from app.services.retrieval import (
    RetrievalScopeError,
    resolve_retrieval_scope,
    run_scoped_retrieval,
)

router = APIRouter(prefix="/api/retrieval", tags=["检索"])


@router.post("/search", response_model=RetrievalSearchResponse)
def search(
    body: RetrievalSearchRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Run hybrid retrieval within the caller's authorized knowledge scope."""
    try:
        if not retrieval_limiter.allow(str(user.id)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "检索过于频繁，请稍后再试")
        with span("rag.scope.resolve", kb_ids=body.kb_ids, doc_ids=body.doc_ids):
            scope = resolve_retrieval_scope(
                db,
                user,
                kb_ids=body.kb_ids,
                doc_ids=body.doc_ids,
            )
    except RetrievalScopeError as exc:
        metrics.increment("retrieval_scope_denied_total", {"status": str(exc.status_code)})
        raise HTTPException(exc.status_code, str(exc)) from exc

    started = time.perf_counter()
    try:
        with span("rag.retrieval", scope_hash=scope.scope_hash, endpoint="search"):
            result = run_scoped_retrieval(
                scope,
                body.query,
                top_k=body.top_k,
                rerank_top_n=body.rerank_top_n,
            )
    except ProviderBlocked as exc:
        metrics.increment("retrieval_requests_total", {"result": "blocked", "endpoint": "search"})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            {"status": "BLOCKED", "message": str(exc)},
        ) from exc
    except RuntimeError as exc:
        metrics.increment("retrieval_requests_total", {"result": "failure", "endpoint": "search"})
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            {"status": "FAIL", "message": str(exc)[:300]},
        ) from exc
    except Exception as exc:
        metrics.increment("retrieval_requests_total", {"result": "failure", "endpoint": "search"})
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            {"status": "FAIL", "message": "检索失败"},
        ) from exc
    metrics.observe(
        "retrieval_duration_seconds",
        time.perf_counter() - started,
        {"endpoint": "search"},
    )
    metrics.increment("retrieval_requests_total", {"result": "success", "endpoint": "search"})
    metrics.increment("retrieval_sources_total", {"endpoint": "search"}, value=len(result.sources))
    if result.degraded:
        metrics.increment("retrieval_degraded_total", {"endpoint": "search"})

    return RetrievalSearchResponse(
        sources=result.sources,
        context=result.context,
        trace={
            **result.trace,
            "scope": {
                "kb_ids": scope.kb_ids,
                "version_ids": scope.version_ids,
                "doc_ids": scope.doc_ids,
                "resolved_doc_ids": scope.resolved_doc_ids,
            },
            "embedding_profile": scope.profile,
        },
        degraded=result.degraded,
        warnings=result.warnings,
    )
