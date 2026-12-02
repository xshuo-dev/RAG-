"""Answer providers: explicit extractive baseline or real LLM when configured."""
from __future__ import annotations

import re

from app.agent.evidence import overlap_score
from app.core.config import settings
from app.schemas.chat import SourceOut
from app.services.llm import (
    LLMCallStats,
    active_llm_provider,
    build_messages,
    complete_chat,
    llm_credential_configured,
)
from app.services.rag_service import SYSTEM_PROMPT, build_prompt

NO_EVIDENCE_ANSWER = "知识库中暂无相关信息。"
_SENTENCE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")


def resolve_answer_mode() -> str:
    provider = settings.agent_answer_provider.lower()
    if provider == "auto":
        # 只有当前 Provider 自身的凭据可用时才走 LLM；绝不把 DashScope Key 当 DeepSeek 用。
        if active_llm_provider() in {"none", "disabled", "off", "local"}:
            return "extractive"
        return "llm" if llm_credential_configured() else "extractive"
    if provider in {"llm", "extractive"}:
        return provider
    raise ValueError(f"未知的 AGENT_ANSWER_PROVIDER={provider}")


def _sentences(text: str) -> list[str]:
    return [
        match.group(0).strip()
        for match in _SENTENCE.finditer(text)
        if len(match.group(0).strip()) >= 4
    ]


def extractive_answer(
    question: str,
    subqueries: list[str],
    sources: list[SourceOut],
    *,
    max_sentences: int = 4,
) -> str:
    """Verbatim sentence extraction with citations. This is not an LLM answer."""
    queries = [question, *subqueries]
    candidates: list[tuple[float, int, str]] = []
    for index, source in enumerate(sources, start=1):
        for sentence in _sentences(source.text):
            score = max(overlap_score(query, sentence) for query in queries)
            if score > 0:
                candidates.append((score, index, sentence))
    if not candidates:
        return NO_EVIDENCE_ANSWER
    candidates.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[tuple[int, str]] = []
    seen: set[str] = set()
    for _, index, sentence in candidates:
        key = re.sub(r"\s+", "", sentence)
        if key in seen:
            continue
        seen.add(key)
        chosen.append((index, sentence))
        if len(chosen) >= max_sentences:
            break
    return "\n".join(f"[{index}] {sentence}" for index, sentence in chosen)


def llm_answer(
    question: str,
    sources: list[SourceOut],
    *,
    stats: LLMCallStats | None = None,
) -> str:
    # 与 chat 路径保持同一上下文上限：Graph 扩展可能一次追加几十条 chunk，
    # 全量拼接会把 prompt 顶爆或让 token 成本翻倍。
    budget = settings.max_context_chars
    blocks: list[str] = []
    used = 0
    for index, source in enumerate(sources, start=1):
        header = f"[{index}] {source.filename}\n"
        remaining = budget - used - len(header)
        if remaining < 80:
            break
        body = source.text[:remaining]
        blocks.append(header + body)
        used += len(header) + len(body)
    context = "\n\n".join(blocks)
    return complete_chat(
        build_messages(SYSTEM_PROMPT, [], build_prompt(context, question)),
        stats=stats,
    ).strip()

