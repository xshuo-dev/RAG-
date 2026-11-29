"""Deterministic Graph RAG construction from published chunks.

Graph construction never depends on an LLM: entities and relations are derived
from a curated lexicon plus co-occurrence within a chunk. Graph data is always
scoped to a single published document version so it can be rebuilt or purged
without touching active retrieval state.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation
from app.models.knowledge import ChunkRecord, DocumentVersion

_SYSTEM_SUFFIXES = ("系统", "平台", "服务", "流程", "机制", "模块", "引擎")
_METRIC_SUFFIXES = ("指标", "率", "度", "评分", "得分")

_LEXICON: dict[str, str] = {
    "订单": "concept",
    "订单系统": "system",
    "库存": "concept",
    "库存系统": "system",
    "物流": "concept",
    "物流系统": "system",
    "配送": "concept",
    "仓储": "concept",
    "仓库": "concept",
    "客服": "concept",
    "客服系统": "system",
    "售后": "concept",
    "退换货": "concept",
    "支付": "concept",
    "支付系统": "system",
    "商品": "concept",
    "商品信息": "concept",
    "商品管理": "concept",
    "价格": "concept",
    "优惠券": "concept",
    "会员": "concept",
    "会员系统": "system",
    "积分": "concept",
    "评价": "concept",
    "评论": "concept",
    "发票": "concept",
    "商家": "concept",
    "店铺": "concept",
    "平台": "system",
    "供应链": "concept",
    "营销": "concept",
    "营销系统": "system",
    "活动": "concept",
    "直播": "concept",
    "搜索": "concept",
    "推荐": "concept",
    "推荐系统": "system",
    "算法": "concept",
    "模型": "concept",
    "向量": "concept",
    "知识库": "concept",
    "检索": "concept",
    "问答": "concept",
    "用户": "concept",
    "用户画像": "concept",
    "转化率": "metric",
    "留存率": "metric",
    "满意度": "metric",
    "准确率": "metric",
    "数据": "concept",
    "数据分析": "concept",
    "报表": "concept",
    "审计": "concept",
    "权限": "concept",
    "安全": "concept",
    "合规": "concept",
    "RAG": "concept",
}

_LEXICON_ORDERED = sorted(_LEXICON, key=len, reverse=True)
_QUOTED_RE = re.compile(r"[“\"『「『]([^”\"』」』]{2,40})[”\"』」』]")
_LATIN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]{2,}(?:[ -][A-Za-z0-9]{2,})*\b")
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?\n]")


@dataclass(slots=True)
class EntityCandidate:
    name: str
    kind: str


@dataclass(slots=True)
class GraphBuildStats:
    version_id: int
    chunk_count: int
    entity_count: int
    relation_count: int
    link_count: int

    def as_dict(self) -> dict:
        return {
            "version_id": self.version_id,
            "chunk_count": self.chunk_count,
            "entity_count": self.entity_count,
            "relation_count": self.relation_count,
            "link_count": self.link_count,
        }


def canonical_hash(name: str) -> str:
    normalized = re.sub(r"\s+", " ", name.strip()).lower()
    return hashlib.sha256(normalized.encode()).hexdigest()[:32]


def _classify(name: str) -> str:
    if name in _LEXICON:
        return _LEXICON[name]
    if name.endswith(_SYSTEM_SUFFIXES):
        return "system"
    if name.endswith(_METRIC_SUFFIXES):
        return "metric"
    return "concept"


def extract_entities(text: str) -> list[EntityCandidate]:
    """Extract deterministic entity candidates, avoiding overlapping spans."""
    found: list[EntityCandidate] = []
    seen: set[str] = set()
    masked = [False] * len(text)

    def _add(name: str) -> None:
        key = name.strip().lower()
        if not name.strip() or key in seen:
            return
        seen.add(key)
        found.append(EntityCandidate(name=name.strip(), kind=_classify(name)))

    for term in _LEXICON_ORDERED:
        start = 0
        while True:
            index = text.find(term, start)
            if index < 0:
                break
            end = index + len(term)
            if any(masked[index:end]):
                start = index + 1
                continue
            _add(term)
            for position in range(index, end):
                masked[position] = True
            start = end

    for match in _QUOTED_RE.finditer(text):
        _add(match.group(1))
    for match in _LATIN_RE.finditer(text):
        _add(match.group(0))
    return found


def extract_relations(
    text: str, entities: list[EntityCandidate]
) -> list[tuple[str, str, str, float]]:
    """Relations are co-occurrence based; same-sentence pairs get higher confidence."""
    names = [entity.name for entity in entities]
    if len(names) < 2:
        return []
    relations: list[tuple[str, str, str, float]] = []
    seen: set[tuple[str, str]] = set()
    sentences = [part for part in _SENTENCE_SPLIT_RE.split(text) if part.strip()]

    for left_index, left in enumerate(names):
        for right in names[left_index + 1 :]:
            pair = tuple(sorted((left, right)))
            if pair in seen:
                continue
            same_sentence = any(
                pair[0] in sentence and pair[1] in sentence for sentence in sentences
            )
            seen.add(pair)
            relations.append((pair[0], pair[1], "co_occurs", 1.0 if same_sentence else 0.7))
    return relations


def _evidence_snippet(text: str, name: str, limit: int = 200) -> str:
    index = text.find(name)
    if index < 0:
        return text[:limit]
    start = max(0, index - 20)
    return text[start : start + limit].strip()


def purge_graph_for_version(db: Session, version_id: int) -> None:
    """Delete all graph rows attached to a document version."""
    db.execute(delete(GraphEntityChunk).where(GraphEntityChunk.document_version_id == version_id))
    db.execute(delete(GraphRelation).where(GraphRelation.document_version_id == version_id))
    db.execute(
        delete(GraphEntity)
        .where(GraphEntity.document_version_id == version_id)
        .execution_options(synchronize_session=False)
    )


def purge_graph_for_document(db: Session, document_id: int) -> None:
    """Delete graph rows for every version of a document."""
    version_ids = list(
        db.scalars(
            select(DocumentVersion.id).where(DocumentVersion.document_id == document_id)
        ).all()
    )
    if not version_ids:
        return
    db.execute(delete(GraphEntityChunk).where(GraphEntityChunk.document_version_id.in_(version_ids)))
    db.execute(delete(GraphRelation).where(GraphRelation.document_version_id.in_(version_ids)))
    db.execute(delete(GraphEntity).where(GraphEntity.document_version_id.in_(version_ids)))


def build_graph_for_version(db: Session, version_id: int) -> GraphBuildStats:
    """Rebuild the entity/relation graph for one published version from active chunks."""
    purge_graph_for_version(db, version_id)
    chunks = list(
        db.scalars(
            select(ChunkRecord)
            .where(
                ChunkRecord.document_version_id == version_id,
                ChunkRecord.active.is_(True),
            )
            .order_by(ChunkRecord.ordinal)
        ).all()
    )

    entity_ids: dict[str, int] = {}
    relation_ids: set[str] = set()
    link_count = 0

    for chunk in chunks:
        candidates = extract_entities(chunk.text)
        for candidate in candidates:
            digest = canonical_hash(candidate.name)
            existing = db.scalar(
                select(GraphEntity).where(
                    GraphEntity.canonical_hash == digest,
                    GraphEntity.document_version_id == version_id,
                )
            )
            if existing is None:
                existing = GraphEntity(
                    name=candidate.name[:255],
                    kind=candidate.kind,
                    canonical_hash=digest,
                    document_version_id=version_id,
                    kb_id=int(chunk.kb_id or 0),
                    occurrence_count=1,
                )
                db.add(existing)
                db.flush()
            else:
                existing.occurrence_count = int(existing.occurrence_count) + 1
                existing.updated_at = datetime.now(UTC)
            entity_ids[candidate.name] = existing.id

            exists = db.scalar(
                select(GraphEntityChunk.id).where(
                    GraphEntityChunk.entity_id == existing.id,
                    GraphEntityChunk.chunk_id == chunk.chunk_id,
                )
            )
            if exists is None:
                db.add(
                    GraphEntityChunk(
                        entity_id=existing.id,
                        chunk_id=chunk.chunk_id,
                        document_version_id=version_id,
                        kb_id=int(chunk.kb_id or 0),
                        evidence_text=_evidence_snippet(chunk.text, candidate.name),
                    )
                )
                link_count += 1

        for source, target, relation, confidence in extract_relations(chunk.text, candidates):
            digest = canonical_hash(f"{source}|{target}|{relation}")
            if digest in relation_ids:
                continue
            source_id = entity_ids.get(source)
            target_id = entity_ids.get(target)
            if source_id is None or target_id is None:
                continue
            db.add(
                GraphRelation(
                    source_entity_id=source_id,
                    target_entity_id=target_id,
                    relation=relation,
                    canonical_hash=digest,
                    document_version_id=version_id,
                    kb_id=int(chunk.kb_id or 0),
                    evidence_text=chunk.text[:500],
                    confidence=confidence,
                )
            )
            relation_ids.add(digest)

    db.flush()
    return GraphBuildStats(
        version_id=version_id,
        chunk_count=len(chunks),
        entity_count=len(entity_ids),
        relation_count=len(relation_ids),
        link_count=link_count,
    )
