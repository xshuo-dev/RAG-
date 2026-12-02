"""Optional Graph RAG tool: scoped multi-hop entity expansion.

Expansion starts from entities present in an initial retrieval result, walks the
entity/relation graph up to the configured hop limit, and returns the underlying
chunks as evidence sources. Every query is filtered by the caller's resolved
retrieval scope; any failure degrades to a no-op instead of breaking retrieval.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation
from app.models.knowledge import ChunkRecord
from app.schemas.chat import SourceOut
from app.services.graph_service import canonical_hash, extract_entities
from app.services.retrieval import RetrievalScope


@dataclass(slots=True)
class GraphExpansionResult:
    sources: list[SourceOut] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    relations: list[dict] = field(default_factory=list)
    hops: int = 0
    degraded: bool = False
    warnings: list[str] = field(default_factory=list)


def _scoped_entity_ids(db: Session, scope: RetrievalScope) -> list[int]:
    """Entity ids constrained to versions/kbs inside the caller's scope."""
    kb_filter = GraphEntity.kb_id.in_(scope.kb_ids) if scope.kb_ids else GraphEntity.kb_id == -1
    version_filter = (
        GraphEntity.document_version_id.in_(scope.version_ids)
        if scope.version_ids
        else GraphEntity.document_version_id == -1
    )
    return list(
        db.scalars(select(GraphEntity.id).where(kb_filter, version_filter)).all()
    )


class GraphExpansionTool:
    name = "graph_expand"

    def __init__(self, db: Session, scope: RetrievalScope) -> None:
        self.db = db
        self.scope = scope

    def run(self, seeds: list[str]) -> GraphExpansionResult:
        warnings: list[str] = []
        if not settings.graph_enabled:
            return GraphExpansionResult(warnings=["图检索已禁用，回退普通检索"])
        if self.scope.empty or not seeds:
            return GraphExpansionResult()

        seed_names = [seed for seed in seeds if seed.strip()][: settings.graph_max_candidates]
        try:
            return self._expand(seed_names)
        except Exception as exc:  # noqa: BLE001 graph failures must never break RAG
            warnings.append(f"图扩展失败，已回退普通检索：{type(exc).__name__}: {exc}"[:300])
            return GraphExpansionResult(degraded=True, warnings=warnings)

    def _expand(self, seed_names: list[str]) -> GraphExpansionResult:
        warnings: list[str] = []
        allowed_ids = set(_scoped_entity_ids(self.db, self.scope))
        if not allowed_ids:
            return GraphExpansionResult(warnings=warnings)

        seed_hashes: list[str] = []
        for name in seed_names:
            digest = canonical_hash(name)
            if digest in seed_hashes:
                continue
            seed_hashes.append(digest)

        seed_entities = list(
            self.db.scalars(
                select(GraphEntity).where(
                    GraphEntity.canonical_hash.in_(seed_hashes),
                    GraphEntity.id.in_(allowed_ids),
                )
            ).all()
        )
        if not seed_entities:
            return GraphExpansionResult(warnings=warnings)

        frontier = {entity.name: entity.id for entity in seed_entities}
        visited = dict(frontier)
        relations: list[dict] = []
        hops = 0
        max_hops = max(0, settings.graph_max_hops)

        max_candidates = max(1, settings.graph_max_candidates)
        while hops < max_hops and frontier:
            current_ids = list(frontier.values())
            # 关系按无向对存储（生成时对 pair 排序），只沿 source->target 遍历会丢掉
            # 反向边，因此两个方向都要查。
            edges = list(
                self.db.scalars(
                    select(GraphRelation).where(
                        (GraphRelation.source_entity_id.in_(current_ids))
                        | (GraphRelation.target_entity_id.in_(current_ids))
                    )
                ).all()
            )
            next_frontier: dict[str, int] = {}
            for edge in edges:
                if edge.source_entity_id in current_ids:
                    near_id, far_id = edge.source_entity_id, edge.target_entity_id
                elif edge.target_entity_id in current_ids:
                    near_id, far_id = edge.target_entity_id, edge.source_entity_id
                else:
                    continue
                near = self.db.get(GraphEntity, near_id)
                far = self.db.get(GraphEntity, far_id)
                if near is None or far is None:
                    continue
                if far.id not in allowed_ids or far.name in visited:
                    continue
                visited[far.name] = far.id
                next_frontier[far.name] = far.id
                relations.append(
                    {
                        "from": near.name,
                        "to": far.name,
                        "relation": edge.relation,
                        "confidence": edge.confidence,
                        "version_id": edge.document_version_id,
                    }
                )
                if len(visited) >= max_candidates:
                    break
            if len(visited) >= max_candidates:
                break
            if not next_frontier:
                break
            frontier = next_frontier
            hops += 1

        collected = self._sources_for_entities(list(visited.values()))
        return GraphExpansionResult(
            sources=collected,
            entities=list(visited.keys()),
            relations=relations,
            hops=hops,
            warnings=warnings,
        )

    def _sources_for_entities(self, entity_ids: list[int]) -> list[SourceOut]:
        if not entity_ids:
            return []
        limit = max(1, settings.graph_max_candidates)
        links = list(
            self.db.scalars(
                select(GraphEntityChunk)
                .where(GraphEntityChunk.entity_id.in_(entity_ids))
                .limit(limit * 4)
            ).all()
        )
        if not links:
            return []
        chunks = {
            chunk.chunk_id: chunk
            for chunk in self.db.scalars(
                select(ChunkRecord).where(
                    ChunkRecord.chunk_id.in_({link.chunk_id for link in links})
                )
            ).all()
        }
        sources: list[SourceOut] = []
        seen: set[str] = set()
        for link in links:
            chunk = chunks.get(link.chunk_id)
            if chunk is None or chunk.chunk_id in seen:
                continue
            if link.document_version_id not in self.scope.version_ids:
                continue
            if len(sources) >= limit:
                break
            seen.add(chunk.chunk_id)
            sources.append(
                SourceOut(
                    doc_id=chunk.doc_id,
                    filename=self.scope.doc_name_map.get(chunk.doc_id, ""),
                    text=chunk.text,
                    score=0.0,
                    chunk_id=chunk.chunk_id,
                    version_id=chunk.document_version_id,
                    page=chunk.page,
                    section=chunk.section,
                    kind=chunk.kind,
                    rerank_score=0.0,
                )
            )
        return sources


def entity_seeds_from_texts(texts: list[str]) -> list[str]:
    seeds: list[str] = []
    seen: set[str] = set()
    for text in texts:
        for candidate in extract_entities(text):
            if candidate.name not in seen:
                seen.add(candidate.name)
                seeds.append(candidate.name)
    return seeds
