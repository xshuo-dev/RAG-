"""多会话管理与 RAG 问答路由（SSE 流式）。"""
import json
import time
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.milvus import (
    cache_insert_scoped,
    cache_lookup_scoped,
    recommend_questions_scoped,
)
from app.core.rate_limit import question_limiter
from app.core.security import get_current_user
from app.models.chat import Conversation, Message
from app.models.user import User
from app.observability.context import current_context
from app.observability.llm_usage import (
    record_generation_blocked,
    record_generation_failure,
    record_llm_stats,
)
from app.observability.metrics import metrics
from app.observability.tracing import span
from app.schemas.chat import (
    AskRequest,
    ConversationCreate,
    ConversationOut,
    MessageOut,
    SourceOut,
)
from app.schemas.user import MessageResponse
from app.services.citations import validate_citations
from app.services.embedding import ProviderBlocked, embed_query
from app.services.llm import LLMCallStats, build_messages, stream_chat
from app.services.provider_errors import (
    ProviderHTTPError,
    ProviderStreamError,
    error_payload,
)
from app.services.rag_service import SYSTEM_PROMPT, build_prompt
from app.services.retrieval import (
    RetrievalScopeError,
    resolve_retrieval_scope,
    run_scoped_retrieval,
)

router = APIRouter(prefix="/api", tags=["问答"])

# 会话标题最大长度：取问题前 N 个字符作为标题
TITLE_MAX_LEN = 50
DEFAULT_TITLE = "新对话"
NO_EVIDENCE_ANSWER = "知识库中暂无相关信息。"


def _sse(type_: str, data) -> str:
    return f"data: {json.dumps({'type': type_, 'data': data}, ensure_ascii=False)}\n\n"


def _sse_error(code: str, message: str | None = None, result_status: str = "FAIL") -> str:
    """统一 error 事件：始终返回结构化对象，并附带当前 trace_id 便于定位。"""
    payload = error_payload(code, message, result_status)
    payload["trace_id"] = current_context().get("trace_id", "")
    return _sse("error", payload)


def _parse_sources(raw: str | None) -> list[SourceOut]:
    try:
        return [SourceOut(**item) for item in json.loads(raw or "[]")]
    except (json.JSONDecodeError, TypeError, ValueError):
        return []


# ---------------- 会话管理 ----------------


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """返回当前用户的所有会话，按最近更新时间倒序。"""
    convs = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())
    ).all()
    return [ConversationOut.from_conversation(c) for c in convs]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    body: ConversationCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """显式创建空会话，使“新建对话”立即出现在会话列表。"""
    title = body.title.strip() or DEFAULT_TITLE
    conv = Conversation(user_id=user.id, title=title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationOut.from_conversation(conv)


@router.get("/conversations/{conv_id}/messages", response_model=list[MessageOut])
def list_messages(
    conv_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """返回某个会话的全部消息；不属于当前用户的会话返回 404。"""
    conv = db.get(Conversation, conv_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在")
    msgs = db.scalars(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.id)
    ).all()
    return [_message_out(m) for m in msgs]


@router.delete("/conversations/{conv_id}", response_model=MessageResponse)
def delete_conversation(
    conv_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """删除指定会话及其下所有消息；仅允许删除自己的会话。"""
    conv = db.get(Conversation, conv_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "会话不存在")
    for m in db.scalars(select(Message).where(Message.conversation_id == conv_id)).all():
        db.delete(m)
    db.delete(conv)
    db.commit()
    return MessageResponse(message="会话已删除")


# ---------------- 问答（SSE） ----------------


def _message_out(m: Message) -> MessageOut:
    """把消息记录转换为响应模型，并解析其中的引用来源 JSON。"""
    try:
        sources = [SourceOut(**s) for s in json.loads(m.sources or "[]")]
    except (json.JSONDecodeError, TypeError):
        sources = []
    return MessageOut.from_message(m, sources)


@router.post("/chat")
def chat(
    body: AskRequest,
    user: Annotated[User, Depends(get_current_user)],
):
    """RAG 问答入口：以 SSE 流式返回引用来源与回答增量，含限流与语义缓存。"""
    question = body.question.strip()
    if not question:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "问题不能为空")
    if not question_limiter.allow(str(user.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "提问过于频繁，请稍后再试")

    # 在返回流之前完成权限校验，越权请求直接得到 4xx，而不是 200 + 错误事件。
    try:
        with SessionLocal() as db, span(
            "rag.scope.resolve",
            kb_ids=body.kb_ids,
            doc_ids=body.doc_ids,
        ):
            scope = resolve_retrieval_scope(
                db,
                user,
                kb_ids=body.kb_ids,
                doc_ids=body.doc_ids,
            )
    except RetrievalScopeError as exc:
        metrics.increment("retrieval_scope_denied_total", {"status": str(exc.status_code)})
        raise HTTPException(exc.status_code, str(exc)) from exc

    def event_stream():
        """SSE 生成器：串起 建会话→历史→存问题→查询缓存→检索→流式生成→存回答。

        数据库连接只在三个短事务中短暂持有（建会话/存缓存命中/存回答），
        LLM 流式生成等慢 I/O 期间不占连接，避免高并发下连接池耗尽。
        """
        metrics.increment("chat_requests_total")
        # ---- 阶段 1：短事务——确定会话 / 读历史 / 存用户消息 ----
        with SessionLocal() as db:
            conv = None
            if body.conversation_id:
                conv = db.get(Conversation, body.conversation_id)
                if conv is None or conv.user_id != user.id:
                    yield _sse_error("conversation_not_found", "会话不存在", "FAIL")
                    return
            else:
                conv = Conversation(user_id=user.id, title=question[:TITLE_MAX_LEN])
                db.add(conv)
                db.commit()
                db.refresh(conv)
            conversation_id = conv.id

            # 空会话由前端预创建，首条消息到达后用问题更新标题。
            if conv.title == DEFAULT_TITLE:
                conv.title = question[:TITLE_MAX_LEN]
                db.add(conv)

            history = [
                {"role": m.role, "content": m.content}
                for m in db.scalars(
                    select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)
                ).all()
            ]

            db.add(Message(conversation_id=conv.id, role="user", content=question))
            db.commit()

        # ---- 阶段 2：慢 I/O（向量化/缓存/检索/LLM 流式），不占数据库连接 ----
        if scope.empty:
            result = run_scoped_retrieval(scope, question)
            q_embedding = None
        else:
            try:
                with span("rag.embedding", provider=settings.embedding_provider):
                    q_embedding = embed_query(question)
            except ProviderBlocked as exc:
                metrics.increment("embedding_requests_total", {"result": "blocked"})
                yield _sse_error("provider_blocked", str(exc), "BLOCKED")
                return
            except ProviderHTTPError as exc:
                metrics.increment("embedding_requests_total", {"result": "failure", "code": exc.message})
                yield _sse_error(exc.message, result_status="BLOCKED")
                return
            except Exception:  # noqa: BLE001 不暴露内部细节
                metrics.increment("embedding_requests_total", {"result": "failure"})
                yield _sse_error("embedding_error", "查询向量化失败，请稍后重试", "FAIL")
                return
            metrics.increment("embedding_requests_total", {"result": "success"})

            # 缓存是加速层：任何缓存故障都不能阻断真实检索。
            cache_started = time.perf_counter()
            try:
                with span("rag.cache_lookup", scope_hash=scope.scope_hash):
                    cached = cache_lookup_scoped(q_embedding, scope.scope_hash)
            except Exception:  # noqa: BLE001 cache outage degrades to miss
                cached = None
                metrics.increment("cache_lookup_errors_total")
            metrics.observe("cache_lookup_duration_seconds", time.perf_counter() - cache_started)
            metrics.increment(
                "cache_lookup_total",
                {"result": "hit" if cached else "miss"},
            )
            if cached:
                metrics.increment("chat_cached_total")
                cached_sources = _parse_sources(cached.get("sources_json"))
                cached_answer = cached["answer"]
                yield _sse("sources", [source.model_dump() for source in cached_sources])
                yield _sse(
                    "trace",
                    {
                        "cached": True,
                        "cache_score": cached.get("score", 0.0),
                        "scope": {
                            "kb_ids": scope.kb_ids,
                            "version_ids": scope.version_ids,
                            "doc_ids": scope.doc_ids,
                        },
                        "embedding_profile": scope.profile,
                        "degraded": False,
                        "warnings": [],
                    },
                )
                yield _sse("delta", cached_answer)
                validation = validate_citations(cached_answer, len(cached_sources))
                yield _sse("citations", validation.as_dict())
                with SessionLocal() as db:
                    db.add(
                        Message(
                            conversation_id=conversation_id,
                            role="assistant",
                            content=cached_answer,
                            cached=True,
                            sources=json.dumps(
                                [source.model_dump() for source in cached_sources],
                                ensure_ascii=False,
                            ),
                        )
                    )
                    db.commit()
                yield _sse(
                    "done",
                    {
                        "conversation_id": conversation_id,
                        "cached": True,
                        "degraded": False,
                        "evidence": bool(cached_sources),
                        "citation_valid": validation.valid,
                    },
                )
                return

            retrieval_started = time.perf_counter()
            try:
                with span(
                    "rag.retrieval",
                    scope_hash=scope.scope_hash,
                    version_count=len(scope.version_ids),
                ):
                    result = run_scoped_retrieval(
                        scope,
                        question,
                        base_embedding=q_embedding,
                    )
            except ProviderBlocked as exc:
                metrics.increment("retrieval_requests_total", {"result": "blocked"})
                yield _sse_error("provider_blocked", str(exc), "BLOCKED")
                return
            except Exception:  # noqa: BLE001 不把内部细节（路径/traceback）暴露给前端
                metrics.increment("retrieval_requests_total", {"result": "failure"})
                yield _sse_error("retrieval_error", "检索失败，请稍后重试", "FAIL")
                return
            metrics.observe("retrieval_duration_seconds", time.perf_counter() - retrieval_started)
            metrics.increment("retrieval_requests_total", {"result": "success"})
            metrics.increment("retrieval_sources_total", value=len(result.sources))
            if result.degraded:
                metrics.increment("retrieval_degraded_total")

        yield _sse("sources", [source.model_dump() for source in result.sources])
        yield _sse(
            "trace",
            {
                "cached": False,
                "scope": {
                    "kb_ids": scope.kb_ids,
                    "version_ids": scope.version_ids,
                    "doc_ids": scope.doc_ids,
                    "resolved_doc_ids": scope.resolved_doc_ids,
                },
                "retrieval": result.trace,
                "embedding_profile": scope.profile,
                "degraded": result.degraded,
                "warnings": result.warnings,
            },
        )

        if not result.sources:
            metrics.increment("chat_no_evidence_total")
            answer = NO_EVIDENCE_ANSWER
            yield _sse("delta", answer)
            validation = validate_citations(answer, 0)
            yield _sse("citations", validation.as_dict())
            with SessionLocal() as db:
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=answer,
                        cached=False,
                        sources="[]",
                    )
                )
                db.commit()
            yield _sse(
                "done",
                {
                    "conversation_id": conversation_id,
                    "cached": False,
                    "degraded": result.degraded,
                    "evidence": False,
                    "citation_valid": validation.valid,
                },
            )
            return

        messages = build_messages(
            SYSTEM_PROMPT,
            history,
            build_prompt(result.context, question),
        )
        parts: list[str] = []
        llm_stats = LLMCallStats()
        try:
            with span(
                "llm.stream",
                provider=settings.llm_provider,
                model=settings.llm_model,
            ):
                for delta in stream_chat(messages, stats=llm_stats):
                    parts.append(delta)
                    yield _sse("delta", delta)
        except ProviderBlocked as exc:
            metrics.increment("llm_requests_total", {"result": "blocked"})
            record_generation_blocked("chat")
            yield _sse_error("provider_blocked", str(exc), "BLOCKED")
            return
        except ProviderHTTPError as exc:
            # 明确区分 401（鉴权失败）/429（限流）/5xx（不可用），不伪装成普通回答。
            metrics.increment("llm_requests_total", {"result": "failure", "code": exc.message})
            record_generation_failure("chat", exc.message)
            metrics.observe("llm_latency_seconds", llm_stats.latency_ms / 1000.0 if llm_stats.latency_ms else 0.0)
            yield _sse_error(exc.message, result_status="BLOCKED")
            return
        except ProviderStreamError as exc:
            metrics.increment("llm_requests_total", {"result": "failure", "code": exc.code})
            record_generation_failure("chat", exc.code)
            metrics.observe("llm_latency_seconds", llm_stats.latency_ms / 1000.0 if llm_stats.latency_ms else 0.0)
            yield _sse_error("stream_interrupted", exc.message, "FAIL")
            return
        except Exception:  # noqa: BLE001 供应商错误不进入回答
            metrics.increment("llm_requests_total", {"result": "failure"})
            record_generation_failure("chat", "llm_error")
            yield _sse_error("llm_error", "生成回答失败，请稍后重试", "FAIL")
            return
        metrics.increment("llm_requests_total", {"result": "success", "degraded": str(llm_stats.degraded).lower()})
        if llm_stats.latency_ms:
            metrics.observe("llm_latency_seconds", llm_stats.latency_ms / 1000.0)
        record_llm_stats(llm_stats, "chat")
        answer = "".join(parts)
        validation = validate_citations(answer, len(result.sources))
        yield _sse("citations", validation.as_dict())

        # 相似问题推荐：写缓存之前检索相近历史提问，避免匹配到本次问题本身
        related: list[str] = []
        if q_embedding is not None:
            try:
                related = recommend_questions_scoped(q_embedding, scope.scope_hash)
            except Exception:  # noqa: BLE001 recommendation failure is non-fatal
                related = []
        if related:
            yield _sse("related", related)

        # ---- 阶段 3：短事务——保存回答 ----
        with SessionLocal() as db:
            db.add(
                Message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=answer,
                    sources=json.dumps(
                        [source.model_dump() for source in result.sources],
                        ensure_ascii=False,
                    ),
                )
            )
            conv = db.get(Conversation, conversation_id)
            if conv is not None:
                conv.title = conv.title or question[:TITLE_MAX_LEN]
                # 显式触碰 updated_at：只插入 Message 不会触发 Conversation 的
                # onupdate，会话列表就永远不会把刚聊过的会话排到前面。
                conv.updated_at = datetime.now(UTC)
            db.commit()
        if answer:
            try:
                cache_insert_scoped(
                    question,
                    answer,
                    q_embedding,
                    scope_hash=scope.scope_hash,
                    sources_json=json.dumps(
                        [source.model_dump() for source in result.sources],
                        ensure_ascii=False,
                    ),
                )
            except Exception:  # noqa: BLE001 cache write failure must not fail the answer
                pass
        yield _sse(
            "done",
            {
                "conversation_id": conversation_id,
                "cached": False,
                "degraded": result.degraded,
                "evidence": True,
                "citation_valid": validation.valid,
                "llm": llm_stats.as_dict(),
            },
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
