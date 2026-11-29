"""Milvus Lite 向量库封装：连接、Collection 管理、混合检索、语义缓存。

- 文档库 document_chunks：text + dense(1024) + sparse(BM25/jieba)，供混合检索
- 缓存库 semantic_cache：query + answer + dense，供语义缓存（替代 Redis）
"""
from __future__ import annotations

import time
from functools import lru_cache

from pymilvus import (
    AnnSearchRequest,
    DataType,
    Function,
    FunctionType,
    MilvusClient,
    RRFRanker,
)

from app.core.config import EMBED_DIM, settings

DOC_COLLECTION = "document_chunks"
CACHE_COLLECTION = "semantic_cache"
CACHE_V2_COLLECTION = "semantic_cache_v2"
MAX_TEXT_LEN = 65535


@lru_cache
def get_milvus_client() -> MilvusClient:
    """返回进程内复用的 Milvus Lite 客户端（本地 .db 文件）。"""
    return MilvusClient(settings.milvus_db_abs)


def _truncate(text: str) -> str:
    return text[: MAX_TEXT_LEN - 1]


def init_collections() -> None:
    """创建所需 collection（幂等，可重复调用）。"""
    client = get_milvus_client()
    if not client.has_collection(DOC_COLLECTION):
        _create_doc_collection(client)
    if not client.has_collection(CACHE_COLLECTION):
        _create_cache_collection(client)
    if not client.has_collection(settings.index_collection):
        _create_v2_collection(client)
    if not client.has_collection(CACHE_V2_COLLECTION):
        _create_v2_cache_collection(client)
    # Milvus Lite 不持久化 load 状态，每个进程启动都需重新加载到内存后才能检索
    client.load_collection(DOC_COLLECTION)
    client.load_collection(CACHE_COLLECTION)
    client.load_collection(settings.index_collection)
    client.load_collection(CACHE_V2_COLLECTION)


def _create_doc_collection(client: MilvusClient) -> None:
    schema = MilvusClient.create_schema(auto_id=True)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("doc_id", DataType.VARCHAR, max_length=32)
    schema.add_field(
        "text",
        DataType.VARCHAR,
        max_length=MAX_TEXT_LEN,
        enable_analyzer=True,
        analyzer_params={"tokenizer": {"type": "jieba"}},
    )
    schema.add_field("dense", DataType.FLOAT_VECTOR, dim=EMBED_DIM)
    schema.add_field("sparse", DataType.SPARSE_FLOAT_VECTOR)
    # BM25 稀疏向量由 text 字段经 jieba 分词自动生成
    schema.add_function(
        Function(
            name="bm25",
            function_type=FunctionType.BM25,
            input_field_names=["text"],
            output_field_names=["sparse"],
        )
    )
    client.create_collection(DOC_COLLECTION, schema=schema)

    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    index.add_index(field_name="sparse", index_type="SPARSE_INVERTED_INDEX", metric_type="BM25")
    client.create_index(DOC_COLLECTION, index)
    client.load_collection(DOC_COLLECTION)


def _create_cache_collection(client: MilvusClient) -> None:
    schema = MilvusClient.create_schema(auto_id=True)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("query", DataType.VARCHAR, max_length=1024)
    schema.add_field("answer", DataType.VARCHAR, max_length=MAX_TEXT_LEN)
    schema.add_field("dense", DataType.FLOAT_VECTOR, dim=EMBED_DIM)
    client.create_collection(CACHE_COLLECTION, schema=schema)

    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    client.create_index(CACHE_COLLECTION, index)
    client.load_collection(CACHE_COLLECTION)


def _create_v2_collection(client: MilvusClient) -> None:
    """Versioned chunk collection with scope filters and page/section lineage."""
    schema = MilvusClient.create_schema(auto_id=False)
    schema.add_field("chunk_id", DataType.VARCHAR, max_length=64, is_primary=True)
    schema.add_field("doc_id", DataType.INT64)
    schema.add_field("version_id", DataType.INT64)
    schema.add_field("kb_id", DataType.INT64)
    schema.add_field("workspace_id", DataType.INT64)
    schema.add_field(
        "text",
        DataType.VARCHAR,
        max_length=MAX_TEXT_LEN,
        enable_analyzer=True,
        analyzer_params={"tokenizer": {"type": "jieba"}},
    )
    schema.add_field("dense", DataType.FLOAT_VECTOR, dim=settings.embedding_dimension)
    schema.add_field("sparse", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field("page", DataType.INT64)
    schema.add_field("section", DataType.VARCHAR, max_length=512)
    schema.add_field("kind", DataType.VARCHAR, max_length=32)
    schema.add_field("content_hash", DataType.VARCHAR, max_length=64)
    schema.add_function(
        Function(
            name="bm25",
            function_type=FunctionType.BM25,
            input_field_names=["text"],
            output_field_names=["sparse"],
        )
    )
    client.create_collection(settings.index_collection, schema=schema)
    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    index.add_index(field_name="sparse", index_type="SPARSE_INVERTED_INDEX", metric_type="BM25")
    client.create_index(settings.index_collection, index)
    client.load_collection(settings.index_collection)


def _create_v2_cache_collection(client: MilvusClient) -> None:
    schema = MilvusClient.create_schema(auto_id=True)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("scope_hash", DataType.VARCHAR, max_length=64)
    schema.add_field("query", DataType.VARCHAR, max_length=2048)
    schema.add_field("answer", DataType.VARCHAR, max_length=MAX_TEXT_LEN)
    schema.add_field("sources_json", DataType.VARCHAR, max_length=MAX_TEXT_LEN)
    schema.add_field("dense", DataType.FLOAT_VECTOR, dim=settings.embedding_dimension)
    schema.add_field("expires_at", DataType.INT64)
    client.create_collection(CACHE_V2_COLLECTION, schema=schema)
    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    client.create_index(CACHE_V2_COLLECTION, index)
    client.load_collection(CACHE_V2_COLLECTION)


# ---------------- 文档块写入 / 删除 ----------------


def insert_chunks(doc_id: int, chunks: list[str], vectors: list[list[float]]) -> None:
    if not chunks:
        return
    client = get_milvus_client()
    rows = [
        {"doc_id": str(doc_id), "text": _truncate(c), "dense": v}
        for c, v in zip(chunks, vectors, strict=True)
    ]
    client.insert(DOC_COLLECTION, rows)


def delete_doc(doc_id: int) -> None:
    client = get_milvus_client()
    # Legacy collection may not exist (e.g. fresh database); deletion is best-effort.
    if client.has_collection(DOC_COLLECTION):
        client.delete(DOC_COLLECTION, filter=f'doc_id == "{doc_id}"')


# ---------------- V2 版本化索引 ----------------


def insert_index_chunks(chunks: list[dict], vectors: list[list[float]]) -> None:
    """Insert versioned chunks after all embeddings have been generated."""
    if not chunks:
        return
    if len(chunks) != len(vectors):
        raise ValueError("chunk 与 vector 数量不一致")
    client = get_milvus_client()
    rows = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        rows.append(
            {
                "chunk_id": chunk["chunk_id"],
                "doc_id": int(chunk["doc_id"]),
                "version_id": int(chunk["version_id"]),
                "kb_id": int(chunk["kb_id"]),
                "workspace_id": int(chunk["workspace_id"]),
                "text": _truncate(chunk["text"]),
                "dense": vector,
                "page": int(chunk.get("page") or 0),
                "section": str(chunk.get("section") or "")[:512],
                "kind": str(chunk.get("kind") or "paragraph")[:32],
                "content_hash": str(chunk.get("content_hash") or "")[:64],
            }
        )
    client.insert(settings.index_collection, rows)


def delete_index_version(version_id: int) -> None:
    client = get_milvus_client()
    client.delete(settings.index_collection, filter=f"version_id == {int(version_id)}")


def delete_index_document(doc_id: int) -> None:
    client = get_milvus_client()
    client.delete(settings.index_collection, filter=f"doc_id == {int(doc_id)}")


def _scope_filter(
    version_ids: list[int],
    kb_ids: list[int],
    doc_ids: list[int] | None = None,
) -> str:
    version_expr = ", ".join(str(int(item)) for item in version_ids)
    kb_expr = ", ".join(str(int(item)) for item in kb_ids)
    expression = f"version_id in [{version_expr}] and kb_id in [{kb_expr}]"
    if doc_ids:
        doc_expr = ", ".join(str(int(item)) for item in doc_ids)
        expression += f" and doc_id in [{doc_expr}]"
    return expression


def _index_hit(hit) -> dict:
    entity = hit["entity"]
    return {
        "chunk_id": entity["chunk_id"],
        "text": entity["text"],
        "doc_id": int(entity["doc_id"]),
        "version_id": int(entity["version_id"]),
        "kb_id": int(entity["kb_id"]),
        "page": int(entity.get("page") or 0),
        "section": entity.get("section") or "",
        "kind": entity.get("kind") or "paragraph",
        "content_hash": entity.get("content_hash") or "",
        "channel_score": float(hit["distance"]),
    }


def search_dense_index(
    query_embedding: list[float],
    *,
    version_ids: list[int],
    kb_ids: list[int],
    top_k: int,
    doc_ids: list[int] | None = None,
) -> list[dict]:
    if not version_ids or not kb_ids:
        return []
    result = get_milvus_client().search(
        settings.index_collection,
        data=[query_embedding],
        anns_field="dense",
        search_params={"metric_type": "COSINE"},
        limit=top_k,
        filter=_scope_filter(version_ids, kb_ids, doc_ids),
        output_fields=[
            "text",
            "doc_id",
            "version_id",
            "kb_id",
            "page",
            "section",
            "kind",
            "content_hash",
            "chunk_id",
        ],
    )
    return [_index_hit(hit) for hit in result[0]] if result else []


def search_sparse_index(
    query_text: str,
    *,
    version_ids: list[int],
    kb_ids: list[int],
    top_k: int,
    doc_ids: list[int] | None = None,
) -> list[dict]:
    if not version_ids or not kb_ids:
        return []
    result = get_milvus_client().search(
        settings.index_collection,
        data=[query_text],
        anns_field="sparse",
        search_params={"metric_type": "BM25"},
        limit=top_k,
        filter=_scope_filter(version_ids, kb_ids, doc_ids),
        output_fields=[
            "text",
            "doc_id",
            "version_id",
            "kb_id",
            "page",
            "section",
            "kind",
            "content_hash",
            "chunk_id",
        ],
    )
    return [_index_hit(hit) for hit in result[0]] if result else []


def search_index(
    query_embedding: list[float],
    query_text: str,
    *,
    version_ids: list[int],
    kb_ids: list[int],
    top_k: int = 12,
    doc_ids: list[int] | None = None,
) -> list[dict]:
    """Hybrid search limited to explicitly published versions and allowed knowledge bases."""
    if not version_ids or not kb_ids:
        return []
    client = get_milvus_client()
    version_expr = ", ".join(str(int(item)) for item in version_ids)
    kb_expr = ", ".join(str(int(item)) for item in kb_ids)
    filter_expr = f"version_id in [{version_expr}] and kb_id in [{kb_expr}]"
    if doc_ids:
        doc_expr = ", ".join(str(int(item)) for item in doc_ids)
        filter_expr += f" and doc_id in [{doc_expr}]"

    dense_req = AnnSearchRequest(
        data=[query_embedding],
        anns_field="dense",
        param={"metric_type": "COSINE"},
        limit=top_k,
        expr=filter_expr,
    )
    sparse_req = AnnSearchRequest(
        data=[query_text],
        anns_field="sparse",
        param={"metric_type": "BM25"},
        limit=top_k,
        expr=filter_expr,
    )
    result = client.hybrid_search(
        settings.index_collection,
        reqs=[dense_req, sparse_req],
        ranker=RRFRanker(settings.rrf_k),
        limit=top_k,
        output_fields=[
            "text",
            "doc_id",
            "version_id",
            "kb_id",
            "page",
            "section",
            "kind",
            "content_hash",
            "chunk_id",
        ],
    )
    hits: list[dict] = []
    for hit in result[0]:
        entity = hit["entity"]
        hits.append(
            {
                "chunk_id": entity["chunk_id"],
                "text": entity["text"],
                "doc_id": int(entity["doc_id"]),
                "version_id": int(entity["version_id"]),
                "kb_id": int(entity["kb_id"]),
                "page": int(entity.get("page") or 0),
                "section": entity.get("section") or "",
                "kind": entity.get("kind") or "paragraph",
                "content_hash": entity.get("content_hash") or "",
                "score": round(hit["distance"], 4),
            }
        )
    return hits


# ---------------- 检索 ----------------


def hybrid_search(query_embedding: list[float], query_text: str, top_k: int = 20) -> list[dict]:
    """稠密 + 稀疏（BM25）混合检索，RRF 融合，返回按相关度排序的文档块。"""
    client = get_milvus_client()
    dense_req = AnnSearchRequest(
        data=[query_embedding],
        anns_field="dense",
        param={"metric_type": "COSINE"},
        limit=top_k,
    )
    sparse_req = AnnSearchRequest(
        data=[query_text],
        anns_field="sparse",
        param={"metric_type": "BM25"},
        limit=top_k,
    )
    result = client.hybrid_search(
        DOC_COLLECTION,
        reqs=[dense_req, sparse_req],
        ranker=RRFRanker(60),
        limit=top_k,
        output_fields=["text", "doc_id"],
    )
    hits: list[dict] = []
    for hit in result[0]:
        entity = hit["entity"]
        hits.append(
            {
                "text": entity["text"],
                "doc_id": int(entity["doc_id"]),
                "score": round(hit["distance"], 4),
            }
        )
    return hits


# ---------------- 语义缓存 ----------------


def cache_lookup(query_embedding: list[float], threshold: float = 0.92) -> str | None:
    """按查询向量找语义最相近的已缓存问答，超过阈值则命中返回答案。"""
    client = get_milvus_client()
    result = client.search(
        CACHE_COLLECTION,
        data=[query_embedding],
        anns_field="dense",
        limit=1,
        output_fields=["answer"],
    )
    if not result or not result[0]:
        return None
    hit = result[0][0]
    if hit["distance"] >= threshold:
        return hit["entity"]["answer"]
    return None


def cache_insert(query: str, answer: str, query_embedding: list[float]) -> None:
    client = get_milvus_client()
    client.insert(
        CACHE_COLLECTION,
        [{"query": query, "answer": answer, "dense": query_embedding}],
    )


def cache_lookup_scoped(
    query_embedding: list[float],
    scope_hash: str,
    threshold: float | None = None,
) -> dict | None:
    """Return a semantically similar cached answer only within the same scope/version."""
    client = get_milvus_client()
    result = client.search(
        CACHE_V2_COLLECTION,
        data=[query_embedding],
        anns_field="dense",
        limit=1,
        filter=f'scope_hash == "{scope_hash}" and expires_at > {int(time.time())}',
        output_fields=["answer", "sources_json", "query"],
    )
    if not result or not result[0]:
        return None
    hit = result[0][0]
    if hit["distance"] < (threshold if threshold is not None else settings.cache_threshold):
        return None
    return {
        "answer": hit["entity"]["answer"],
        "sources_json": hit["entity"].get("sources_json") or "[]",
        "query": hit["entity"].get("query") or "",
        "score": float(hit["distance"]),
    }


def cache_insert_scoped(
    query: str,
    answer: str,
    query_embedding: list[float],
    *,
    scope_hash: str,
    sources_json: str,
) -> None:
    client = get_milvus_client()
    client.insert(
        CACHE_V2_COLLECTION,
        [
            {
                "scope_hash": scope_hash,
                "query": query[:2048],
                "answer": answer,
                "sources_json": sources_json[:MAX_TEXT_LEN],
                "dense": query_embedding,
                "expires_at": int(time.time()) + settings.cache_ttl_seconds,
            }
        ],
    )


def recommend_questions_scoped(
    query_embedding: list[float],
    scope_hash: str,
    top_k: int = 3,
    threshold: float = 0.65,
) -> list[str]:
    client = get_milvus_client()
    result = client.search(
        CACHE_V2_COLLECTION,
        data=[query_embedding],
        anns_field="dense",
        limit=top_k + 3,
        filter=f'scope_hash == "{scope_hash}" and expires_at > {int(time.time())}',
        output_fields=["query"],
    )
    if not result or not result[0]:
        return []
    seen: set[str] = set()
    questions: list[str] = []
    for hit in result[0]:
        if hit["distance"] < threshold:
            continue
        question = hit["entity"].get("query")
        if question and question not in seen:
            seen.add(question)
            questions.append(question)
        if len(questions) >= top_k:
            break
    return questions


def recommend_questions(
    query_embedding: list[float], top_k: int = 3, threshold: float = 0.65
) -> list[str]:
    """在语义缓存里检索与当前问题相近的历史提问，用于「相似问题推荐」。"""
    client = get_milvus_client()
    result = client.search(
        CACHE_COLLECTION,
        data=[query_embedding],
        anns_field="dense",
        limit=top_k + 2,
        output_fields=["query"],
    )
    if not result or not result[0]:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for hit in result[0]:
        if hit["distance"] < threshold:
            continue
        q = hit["entity"].get("query")
        if q and q not in seen:
            seen.add(q)
            out.append(q)
        if len(out) >= top_k:
            break
    return out
