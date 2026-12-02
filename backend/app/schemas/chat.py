"""问答相关 Pydantic 模型。"""
from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    kb_ids: list[int] | None = None
    doc_ids: list[int] | None = None


class SourceOut(BaseModel):
    doc_id: int
    filename: str
    text: str
    score: float
    chunk_id: str = ""
    version_id: int = 0
    page: int = 0
    section: str = ""
    kind: str = "paragraph"
    rerank_score: float = 0.0


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    cached: bool
    created_at: str
    sources: list[SourceOut] = []

    @classmethod
    def from_message(cls, m, sources: list[SourceOut]) -> "MessageOut":
        return cls(
            id=m.id,
            role=m.role,
            content=m.content,
            cached=m.cached,
            created_at=m.created_at.strftime("%Y-%m-%d %H:%M") if m.created_at else "",
            sources=sources,
        )


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: str
    updated_at: str

    @classmethod
    def from_conversation(cls, c) -> "ConversationOut":
        return cls(
            id=c.id,
            title=c.title,
            created_at=c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
            updated_at=c.updated_at.strftime("%Y-%m-%d %H:%M") if c.updated_at else "",
        )


class ConversationCreate(BaseModel):
    title: str = Field(default="新对话", min_length=1, max_length=128)


class RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    kb_ids: list[int] | None = None
    doc_ids: list[int] | None = None
    top_k: int = Field(default=12, ge=1, le=50)
    rerank_top_n: int = Field(default=6, ge=0, le=20)


class RetrievalSearchResponse(BaseModel):
    sources: list[SourceOut]
    context: str
    trace: dict
    degraded: bool
    warnings: list[str]


class AgentAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    kb_ids: list[int] | None = None
    doc_ids: list[int] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=20)
    max_tool_calls: int | None = Field(default=None, ge=1, le=50)


class AgentAskResponse(BaseModel):
    status: str
    answer: str
    sources: list[SourceOut]
    citations: dict
    plan: list[dict]
    steps: list[dict]
    evidence: dict
    stop_reason: str
    answer_mode: str
    evidence_level: str
    trace: dict
    degraded: bool
    warnings: list[str]
