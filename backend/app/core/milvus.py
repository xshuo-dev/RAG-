"""Milvus Lite 向量库封装：连接、Collection 管理、混合检索、语义缓存。

- 文档库 document_chunks：text + dense(1024) + sparse(BM25/jieba)，供混合检索
- 缓存库 semantic_cache：query + answer + dense，供语义缓存（替代 Redis）
"""
from __future__ import annotations

import re
import threading
import time

from pymilvus import (
    AnnSearchRequest,
    DataType,
    Function,
    FunctionType,
    MilvusClient,
    RRFRanker,
)

from app.core.config import EMBED_DIM, settings
from app.services.embedding import embedding_profile

DOC_COLLECTION = "document_chunks"
CACHE_COLLECTION = "semantic_cache"
CACHE_V2_COLLECTION = "semantic_cache_v2"
MAX_TEXT_LEN = 65535


def _default_profile() -> str:
    """与本地确定性嵌入对应的 profile，映射到既有集合名以保留历史数据。"""
    return f"local_hash:v1:{settings.embedding_dimension}"


def profile_collection_name(profile: str) -> str:
    """把 embedding profile 映射为物理隔离的集合名。

    默认本地 profile 复用既有集合名（保留历史向量）；其余 profile 生成独立集合，
    确保不同 Provider/维度的向量不混入同一向量空间。
    """
    if profile == _default_profile():
        return settings.index_collection
    slug = re.sub(r"[^A-Za-z0-9]+", "_", profile).strip("_").lower()
    return f"{settings.index_collection}__{slug}"


def active_collection() -> str:
    """当前生效 profile 对应的物理集合名。写入与检索必须使用同一集合，避免混用。"""
    return profile_collection_name(embedding_profile())


def _profile_cache_collection() -> str:
    """语义缓存集合按 profile 隔离，避免不同向量空间的查询互相污染。"""
    return profile_collection_name(embedding_profile()).replace(
        settings.index_collection, CACHE_V2_COLLECTION
    )


_CLIENT_LOCK = threading.Lock()
_CLIENTS: dict[str, MilvusClient] = {}


def _milvus_client_for(path: str) -> MilvusClient:
    """按数据库路径缓存 Milvus Lite 客户端。

    以路径为键，使同一进程内不同 Milvus 库各自持有稳定客户端，
    避免客户端被回收导致 Milvus Lite 服务释放、与后续连接产生竞态。
    """
    client = _CLIENTS.get(path)
    if client is None:
        with _CLIENT_LOCK:
            client = _CLIENTS.get(path)
            if client is None:
                client = MilvusClient(path)
                _CLIENTS[path] = client
    return client


def get_milvus_client() -> MilvusClient:
    """返回当前配置 Milvus 库对应的进程内复用客户端（本地 .db 文件）。"""
    return _milvus_client_for(settings.milvus_db_abs)


def reset_milvus_client(path: str | None = None) -> None:
    """精确重置指定路径的 Milvus 客户端。

    恢复 Milvus 文件后需要重建连接，但只应丢弃该路径的客户端，
    不能清空其它正在使用的客户端，否则会触发 Milvus Lite 重连竞态。
    """
    with _CLIENT_LOCK:
        if path is None:
            _CLIENTS.pop(settings.milvus_db_abs, None)
        else:
            _CLIENTS.pop(path, None)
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
    # 当前 embedding profile 对应的物理集合：不同 Provider/维度隔离，避免向量空间混用
    active_collection = profile_collection_name(embedding_profile())
    if active_collection != settings.index_collection and not client.has_collection(active_collection):
        _create_v2_collection(client, collection_name=active_collection)
    active_cache = _profile_cache_collection()
    if active_cache != CACHE_V2_COLLECTION and not client.has_collection(active_cache):
        _create_v2_cache_collection(client, collection_name=active_cache)
    # Milvus Lite 不持久化 load 状态，每个进程启动都需重新加载到内存后才能检索
    client.load_collection(DOC_COLLECTION)
    client.load_collection(CACHE_COLLECTION)
    client.load_collection(settings.index_collection)
    client.load_collection(CACHE_V2_COLLECTION)
    if active_collection != settings.index_collection:
        client.load_collection(active_collection)
    if active_cache != CACHE_V2_COLLECTION:
        client.load_collection(active_cache)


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


def _create_v2_collection(client: MilvusClient, collection_name: str | None = None) -> None:
    """Versioned chunk collection with scope filters and page/section lineage."""
    collection = collection_name or settings.index_collection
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
    client.create_collection(collection, schema=schema)
    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    index.add_index(field_name="sparse", index_type="SPARSE_INVERTED_INDEX", metric_type="BM25")
    client.create_index(collection, index)
    client.load_collection(collection)


def _create_v2_cache_collection(client: MilvusClient, collection_name: str | None = None) -> None:
    collection = collection_name or CACHE_V2_COLLECTION
    schema = MilvusClient.create_schema(auto_id=True)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("scope_hash", DataType.VARCHAR, max_length=64)
    schema.add_field("query", DataType.VARCHAR, max_length=2048)
    schema.add_field("answer", DataType.VARCHAR, max_length=MAX_TEXT_LEN)
    schema.add_field("sources_json", DataType.VARCHAR, max_length=MAX_TEXT_LEN)
    schema.add_field("dense", DataType.FLOAT_VECTOR, dim=settings.embedding_dimension)
    schema.add_field("expires_at", DataType.INT64)
    client.create_collection(collection, schema=schema)
    index = client.prepare_index_params()
    index.add_index(field_name="dense", index_type="FLAT", metric_type="COSINE")
    client.create_index(collection, index)
    client.load_collection(collection)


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


def insert_index_chunks(
    chunks: list[dict],
    vectors: list[list[float]],
    collection: str | None = None,
) -> None:
    """Insert versioned chunks after all embeddings have been generated."""
    if not chunks:
        return
    if len(chunks) != len(vectors):
        raise ValueError("chunk 与 vector 数量不一致")
    target = collection or active_collection()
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
    client.insert(target, rows)


def delete_index_version(version_id: int, collection: str | None = None) -> None:
    client = get_milvus_client()
    target = collection or active_collection()
    client.delete(target, filter=f"version_id == {int(version_id)}")


def delete_index_document(doc_id: int, collection: str | None = None) -> None:
    client = get_milvus_client()
    target = collection or active_collection()
    client.delete(target, filter=f"doc_id == {int(doc_id)}")


def list_index_version_ids(collection: str | None = None) -> list[int]:
    """返回集合中出现过的所有 version_id（迁移与校验使用，不依赖向量检索）。"""
    client = get_milvus_client()
    target = collection or active_collection()
    if not client.has_collection(target):
        return []
    result = client.query(target, filter="", output_fields=["version_id"])
    ids: set[int] = set()
    for row in result:
        try:
            ids.add(int(row.get("version_id")))
        except (TypeError, ValueError):
            continue
    return sorted(ids)


def query_index_chunks(
    version_ids: list[int],
    collection: str | None = None,
) -> list[dict]:
    """按版本集合读取全部索引行（迁移数据源），返回规范化 dict。"""
    if not version_ids:
        return []
    client = get_milvus_client()
    target = collection or active_collection()
    if not client.has_collection(target):
        return []
    version_expr = ", ".join(str(int(item)) for item in version_ids)
    result = client.query(
        target,
        filter=f"version_id in [{version_expr}]",
        output_fields=[
            "chunk_id",
            "doc_id",
            "version_id",
            "kb_id",
            "workspace_id",
            "text",
            "page",
            "section",
            "kind",
            "content_hash",
        ],
    )
    rows: list[dict] = []
    for row in result:
        rows.append(
            {
                "chunk_id": row.get("chunk_id"),
                "doc_id": int(row.get("doc_id")),
                "version_id": int(row.get("version_id")),
                "kb_id": int(row.get("kb_id")),
                "workspace_id": int(row.get("workspace_id") or 0),
                "text": row.get("text") or "",
                "page": int(row.get("page") or 0),
                "section": row.get("section") or "",
                "kind": row.get("kind") or "paragraph",
                "content_hash": row.get("content_hash") or "",
            }
        )
    return rows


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
    collection: str | None = None,
) -> list[dict]:
    if not version_ids or not kb_ids:
        return []
    target = collection or active_collection()
    result = get_milvus_client().search(
        target,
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
    collection: str | None = None,
) -> list[dict]:
    if not version_ids or not kb_ids:
        return []
    target = collection or active_collection()
    result = get_milvus_client().search(
        target,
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
    collection: str | None = None,
) -> list[dict]:
    """Hybrid search limited to explicitly published versions and allowed knowledge bases."""
    if not version_ids or not kb_ids:
        return []
    target = collection or active_collection()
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
        target,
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
    target = _profile_cache_collection()
    result = client.search(
        target,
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
    target = _profile_cache_collection()
    client.insert(
        target,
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
    target = _profile_cache_collection()
    result = client.search(
        target,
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
