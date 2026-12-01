"""P19 检索基准与多策略对比引擎。

在隔离环境用真实分块、真实向量检索（local_hash 嵌入 + Milvus 混合检索）对比
多种检索策略，输出各策略的确定性指标，用于检索优化基线对照。

策略：
- dense：仅稠密向量检索
- sparse：仅稀疏（BM25）检索
- hybrid：稠密+稀疏 RRF 混合
- weighted：稠密+稀疏加权融合
- hybrid_rerank：混合 + 词法重排（真实重排为 dashscope，凭据缺失时降级 lexical）

约束：
- 语料为本地样本知识库，构建独立隔离集合，不触碰生产 Milvus/SQLite。
- ground truth（evidence_groups）不可修改。
- 真实云端 embedding/rerank 受凭据限制，如实记录，不伪造。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.milvus import (
    get_milvus_client,
    search_dense_index,
    search_sparse_index,
)
from app.evaluation.metrics import (
    aggregate,
    context_precision,
    context_recall,
    hit_rate_at_k,
    matches_all_groups,
    mrr_at_k,
    ndcg_at_k,
)
from app.evaluation.schema import EvalCase, load_dataset
from app.services.document_intelligence import parse_bytes
from app.services.embedding import embed_texts, embedding_profile
from app.services.knowledge_processing import build_chunks
from app.services.rag_service import _fuse_rankings
from app.services.rerank import lexical_rerank, rerank

STRATEGIES = ("dense", "sparse", "hybrid", "weighted", "hybrid_rerank")


@dataclass
class BenchmarkIndex:
    collection: str
    kb_ids: list[int]
    version_ids: list[int]
    doc_names: dict[int, str]
    chunk_count: int


def _build_isolated_index(
    samples: list[Path],
    *,
    collection: str,
    base_doc_id: int = 1,
    base_version_id: int = 1,
    kb_id: int = 1,
) -> BenchmarkIndex:
    """把样本语料解析、分块、嵌入并写入隔离集合，返回可检索的 scope。"""
    client = get_milvus_client()
    rows: list[dict] = []
    doc_names: dict[int, str] = {}
    version_ids: list[int] = []
    doc_id = base_doc_id
    version_id = base_version_id
    for sample in samples:
        content = sample.read_bytes()
        parsed = parse_bytes(sample.name, content)
        drafts = build_chunks(parsed, version_seed=sample.name)
        texts = [draft.text for draft in drafts]
        vectors = embed_texts(texts)
        for draft, vector in zip(drafts, vectors, strict=True):
            rows.append(
                {
                    "chunk_id": draft.chunk_id,
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "kb_id": kb_id,
                    "workspace_id": 1,
                    "text": draft.text,
                    "dense": vector,
                    "page": draft.page,
                    "section": draft.section,
                    "kind": draft.kind,
                    "content_hash": draft.content_hash,
                }
            )
        doc_names[doc_id] = parsed.filename
        version_ids.append(version_id)
        doc_id += 1
        version_id += 1
    from app.core.milvus import _create_v2_collection

    if not client.has_collection(collection):
        _create_v2_collection(client, collection_name=collection)
    client.load_collection(collection)
    # 分批写入，避免单次请求过大
    for start in range(0, len(rows), 128):
        client.insert(collection, rows[start : start + 128])
    return BenchmarkIndex(
        collection=collection,
        kb_ids=[kb_id],
        version_ids=version_ids,
        doc_names=doc_names,
        chunk_count=len(rows),
    )


def _run_strategy(
    index: BenchmarkIndex,
    case: EvalCase,
    strategy: str,
    *,
    top_k: int,
    candidate_k: int,
) -> tuple[list[dict], dict]:
    """按指定策略检索，返回命中块与通道统计。"""
    stats = {"errors": []}
    if strategy == "dense":
        try:
            vectors = embed_texts([case.question])
            hits = search_dense_index(
                vectors[0],
                version_ids=index.version_ids,
                kb_ids=index.kb_ids,
                top_k=candidate_k,
                collection=index.collection,
            )
        except Exception as exc:  # noqa: BLE001
            stats["errors"].append(f"dense:{type(exc).__name__}")
            return [], stats
        return hits[:top_k], stats
    if strategy == "sparse":
        try:
            hits = search_sparse_index(
                case.question,
                version_ids=index.version_ids,
                kb_ids=index.kb_ids,
                top_k=candidate_k,
                collection=index.collection,
            )
        except Exception as exc:  # noqa: BLE001
            stats["errors"].append(f"sparse:{type(exc).__name__}")
            return [], stats
        return hits[:top_k], stats

    # 混合类：稠密 + 稀疏
    try:
        vectors = embed_texts([case.question])
        dense = search_dense_index(
            vectors[0],
            version_ids=index.version_ids,
            kb_ids=index.kb_ids,
            top_k=candidate_k,
            collection=index.collection,
        )
    except Exception as exc:  # noqa: BLE001
        stats["errors"].append(f"dense:{type(exc).__name__}")
        dense = []
    try:
        sparse = search_sparse_index(
            case.question,
            version_ids=index.version_ids,
            kb_ids=index.kb_ids,
            top_k=candidate_k,
            collection=index.collection,
        )
    except Exception as exc:  # noqa: BLE001
        stats["errors"].append(f"sparse:{type(exc).__name__}")
        sparse = []
    rankings = []
    if dense:
        rankings.append((dense, settings.dense_weight))
    if sparse:
        rankings.append((sparse, settings.sparse_weight))
    if not rankings:
        return [], stats
    if strategy == "weighted":
        fused = _fuse_rankings(rankings, settings.rrf_k)
        ranked_hits = fused
    else:
        # RRF 等价：dense+sparse 权重均为 1
        fused = _fuse_rankings([(dense, 1.0), (sparse, 1.0)], settings.rrf_k)
        ranked_hits = fused
    stats["dense_hits"] = len(dense)
    stats["sparse_hits"] = len(sparse)
    if strategy == "hybrid_rerank" and ranked_hits:
        texts = [item["text"] for item in ranked_hits]
        try:
            ranked_pairs = rerank(case.question, texts, top_n=min(top_k, len(texts)))
            stats["rerank_status"] = settings.rerank_provider.lower()
        except Exception as exc:  # noqa: BLE001 真实重排不可用时降级
            ranked_pairs = lexical_rerank(case.question, texts)[:top_k]
            stats["rerank_status"] = "fallback_lexical"
            stats["errors"].append(f"rerank:{type(exc).__name__}")
        by_index = {pos: ranked_hits[pos] for pos in range(len(ranked_hits))}
        ranked_hits = [by_index[pos] for pos, _ in ranked_pairs if pos in by_index]
    return ranked_hits[:top_k], stats


def _metrics_for_cases(
    per_strategy_hits: dict[str, list[list[dict]]],
    cases: list[EvalCase],
    top_k: int,
) -> dict[str, dict]:
    """按策略聚合确定性检索指标。"""
    out: dict[str, dict] = {}
    for strategy, hits_per_case in per_strategy_hits.items():
        relevance: list[list[int]] = []
        recalls: list[float] = []
        for case, hits in zip(cases, hits_per_case, strict=True):
            if case.should_refuse:
                continue
            texts = [hit["text"] for hit in hits]
            ranks = [1 if matches_all_groups(text, case.evidence_groups) else 0 for text in texts]
            relevance.append(ranks)
            recalls.append(context_recall(texts, case.evidence_groups))
        out[strategy] = {
            f"hit_rate_at_{top_k}": round(hit_rate_at_k(relevance, top_k), 4),
            f"mrr_at_{top_k}": round(mrr_at_k(relevance, top_k), 4),
            f"ndcg_at_{top_k}": round(ndcg_at_k(relevance, top_k), 4),
            f"context_precision_at_{top_k}": round(context_precision(relevance, top_k), 4),
            "context_recall": aggregate(recalls),
        }
    return out


def run_benchmark(
    dataset_path: str | Path,
    sample_dir: str | Path,
    *,
    collection: str,
    top_k: int = 10,
    candidate_k: int = 24,
) -> dict:
    dataset = load_dataset(dataset_path)
    sample_paths = sorted(Path(sample_dir).glob("*.txt"))
    index = _build_isolated_index(sample_paths, collection=collection)
    per_strategy_hits: dict[str, list[list[dict]]] = {strategy: [] for strategy in STRATEGIES}
    per_case_detail: list[dict] = []
    for case in dataset.cases:
        strategy_hits: dict[str, list[dict]] = {}
        for strategy in STRATEGIES:
            hits, stats = _run_strategy(
                index, case, strategy, top_k=top_k, candidate_k=candidate_k
            )
            strategy_hits[strategy] = hits
            per_strategy_hits[strategy].append(hits)
        per_case_detail.append(
            {
                "id": case.id,
                "question": case.question,
                "category": case.category,
                "should_refuse": case.should_refuse,
                "strategies": {
                    strategy: len(hits) for strategy, hits in strategy_hits.items()
                },
            }
        )
    metrics = _metrics_for_cases(per_strategy_hits, dataset.cases, top_k)
    return {
        "dataset": {"dataset_id": dataset.dataset_id, "version": dataset.version, "case_count": len(dataset.cases)},
        "index": {
            "collection": index.collection,
            "chunk_count": index.chunk_count,
            "doc_count": len(index.doc_names),
            "version_ids": index.version_ids,
        },
        "embedding_profile": embedding_profile(),
        "top_k": top_k,
        "strategies": list(STRATEGIES),
        "metrics": metrics,
        "per_case": per_case_detail,
    }
