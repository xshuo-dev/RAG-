# DashScope Provider 接入审计与配置方案（RAG Studio V2）

- 日期：2026-11-29
- 基线：`main` = `721bd03`，本地 `feat/v2-p0-p10` @ `3cb4d6b`
- 范围：Embedding / LLM / Rerank 三个 Provider 的接口审计、配置映射、维度兼容性、接入方案设计
- 约束遵守：**未修改代码、未写入/输出真实 Key、未做任何付费调用、未改动索引维度、未删除知识库或 Milvus 数据、保留全部配置与降级机制。**
- 结论：代码已具备真实 DashScope 接入能力，**只需在 `backend/.env` 填写凭据并调整 Provider 开关即可启用**，无需改代码。

## 1. Provider 接口与配置结构审计

### 1.1 Embedding — `app/services/embedding.py`

| 项目 | 内容 |
|---|---|
| 入口函数 | `embed_texts(texts)` / `embed_query(text)` |
| 支持 Provider | `local_hash`（确定性词法哈希，**明确标注为模拟，非语义模型**）、`dashscope`（真实） |
| 真实调用协议 | **OpenAI 兼容**：`POST {LLM_BASE_URL}/embeddings`，`Authorization: Bearer {DASHSCOPE_API_KEY}` |
| 请求体 | `{"model": EMBEDDING_MODEL, "input": [batch], "dimension": EMBEDDING_DIMENSION}` |
| 缺凭据行为 | 抛 `ProviderBlocked("dashscope_embedding", ...)`，显式阻断，不降级、不伪造 |
| Profile 标识 | `embedding_profile()` → 真实为 `dashscope:{model}:{dim}:v1`，本地为 `local_hash:v1:{dim}` |

### 1.2 LLM — `app/services/llm.py`

| 项目 | 内容 |
|---|---|
| 入口函数 | `stream_chat(messages)`（SSE 流式）、`complete_chat(...)` |
| 支持 Provider | `dashscope`（唯一真实路径） |
| 真实调用协议 | **OpenAI 兼容**：`POST {LLM_BASE_URL}/chat/completions`，`stream=true`，Bearer 认证 |
| 请求体 | `{"model": LLM_MODEL, "messages": [...], "stream": true, "temperature": 0.3, "max_tokens": 1024, "enable_thinking": false}` |
| 缺凭据行为 | `_ensure_provider()` 抛 `ProviderBlocked("dashscope_llm", ...)` |

### 1.3 Rerank — `app/services/rerank.py`

| 项目 | 内容 |
|---|---|
| 入口函数 | `rerank(query, documents, top_n)` |
| 支持 Provider | `dashscope`（真实）、`lexical`（确定性词法，作为降级/显式选项）、`none` |
| 真实调用协议 | **DashScope 原生 text-rerank API**：`POST {DASHSCOPE_BASE_URL}/services/rerank/text-rerank/text-rerank`，Bearer 认证 |
| 请求体 | `{"model": RERANK_MODEL, "input": {"query": q, "documents": [...]}, "parameters": {"return_documents": false, "top_n": n}}` |
| 降级机制 | 调用失败时 `rag_service.py` 捕获异常，回退 `lexical_rerank`，标记 `rerank_status=fallback_lexical`、`degraded=true`（**保留且不破坏**） |

> 三路 Provider 网关均已实现真实调用与显式 `ProviderBlocked`/降级，架构无需改动。

## 2. `.env.example` 与 `.env` 配置映射

`backend/.env.example` 是默认模板；`backend/.env` 为当前生效配置。二者字段一一对应 `app/core/config.py` 的 `Settings`。当前差异（脱敏）：

| 环境变量 | `.env.example` 默认 | 当前 `.env` | 映射字段 | 说明 |
|---|---|---|---|---|
| `DASHSCOPE_API_KEY` | 空 | **空** | `dashscope_api_key` | 真实调用总开关；空则全部 BLOCKED |
| `EMBEDDING_PROVIDER` | `dashscope` | **`local_hash`** | `embedding_provider` | 当前用本地模拟；接入时改为 `dashscope` |
| `LLM_PROVIDER` | `dashscope` | `dashscope` | `llm_provider` | 已配置真实 |
| `RERANK_PROVIDER` | `dashscope` | `dashscope` | `rerank_provider` | 已配置真实 |
| `LLM_BASE_URL` | dashscope compatible-mode | 同 | `llm_base_url` | OpenAI 兼容地址（Embedding/LLM 共用） |
| `DASHSCOPE_BASE_URL` | dashscope `/api/v1` | 同 | `dashscope_base_url` | 原生 API 地址（Rerank 用） |
| `LLM_MODEL` / `EMBEDDING_MODEL` / `RERANK_MODEL` | `qwen-plus` / `text-embedding-v4` / `gte-rerank-v2` | 同 | 对应字段 | 模型名 |
| `EMBEDDING_DIMENSION` | （未显式列出，默认 `1024`） | 默认 | `embedding_dimension` | **勿改**，与 Milvus 维度一致 |

> 说明：`.env.example` 中 `EMBEDDING_PROVIDER` 默认即 `dashscope`，当前 `.env` 被显式改为 `local_hash` 以在无凭据时保持可用。

## 3. 真实模型名称与 API 协议确认

| 能力 | 模型名（默认） | 协议 | 端点 | 认证 |
|---|---|---|---|---|
| LLM 问答 | `qwen-plus` | OpenAI 兼容 Chat Completions（SSE） | `{LLM_BASE_URL}/chat/completions` | Bearer |
| Embedding | `text-embedding-v4` | OpenAI 兼容 Embeddings | `{LLM_BASE_URL}/embeddings` | Bearer |
| Rerank | `gte-rerank-v2` | DashScope 原生 text-rerank | `{DASHSCOPE_BASE_URL}/services/rerank/text-rerank/text-rerank` | Bearer |

依赖已具备：`httpx==0.29.0`（Provider 调用）、`dashscope==2.1.1`、`openai==3.60.0`、`pymilvus[milvus-lite]==3.0.3`。代码直接用 `httpx` 实现，无需新增依赖。

## 4. Embedding 维度兼容性审计（核心）

### 4.1 代码维度来源（单一来源）

- `app/core/config.py`：`EMBED_DIM = 1024`，`embedding_dimension` 默认 `1024`。
- Milvus 建集合与 Embedding 请求**共用**该值，避免两处不一致。

### 4.2 现有 Milvus 集合实际维度（只读实测，未改动）

对 `backend/data/milvus.db` 副本做只读 `describe_collection`：

| 集合 | `dense` 字段 | 维度 |
|---|---|---|
| `document_chunks` | FLOAT_VECTOR | **1024** |
| `rag_chunks_v2`（当前索引集） | FLOAT_VECTOR | **1024** |
| `semantic_cache` | FLOAT_VECTOR | **1024** |
| `semantic_cache_v2` | FLOAT_VECTOR | **1024** |

### 4.3 兼容性结论

- **`text-embedding-v4` 原生支持 1024 维**，且代码请求体显式传 `"dimension": 1024`，与全部 Milvus 集合维度**完全兼容**。
- 入库前有维度门控：`knowledge_processing.py:148` 校验 `len(vectors[0]) == embedding_dimension`，维度不符会拒绝入库（安全网）。
- **维度不变、集合 schema 不变**：切换到真实 Embedding **无需重建 Milvus 集合、无需改维度、无需删数据**，满足约束 6、7。

### 4.4 ⚠️ 需注意：向量语义来源差异

- 现有索引 manifest 记录的 embedding_profile 为 **`local_hash:v1:1024`**（本地词法模拟向量）。
- 切换 `EMBEDDING_PROVIDER=dashscope` 后，**维度仍为 1024，Milvus 不会报错**，但旧文档向量仍是 `local_hash` 生成、新查询向量由 `text-embedding-v4` 生成——**同一集合内混合两种向量模型会降低检索语义质量**。
- **建议（不改维度、不删数据）**：启用真实 Embedding 后，对现有文档执行**重新索引（reindex / 上传新版本）**，用 `text-embedding-v4` 重算向量。缓存作用域已按 profile 隔离（`retrieval_scope_hash` 含 profile），不会跨模型误命中。

## 5. DashScope 接入方案（不改代码，仅配置）

### 5.1 需要填写的环境变量

| 变量 | 是否必填 | 建议值 | 说明 |
|---|---|---|---|
| `DASHSCOPE_API_KEY` | **必填** | 用户提供的密钥 | 三路真实调用的总凭据 |
| `EMBEDDING_PROVIDER` | **接入时改** | `dashscope` | 从 `local_hash` 切换为真实 Embedding |
| `LLM_PROVIDER` | 已是 | `dashscope` | 保持 |
| `RERANK_PROVIDER` | 已是 | `dashscope` | 保持 |
| `LLM_BASE_URL` | 已是 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | OpenAI 兼容地址 |
| `DASHSCOPE_BASE_URL` | 已是 | `https://dashscope.aliyuncs.com/api/v1` | Rerank 原生地址 |
| `LLM_MODEL` | 可选 | `qwen-plus` | 可换 `qwen-turbo`/`qwen-max` 等 |
| `EMBEDDING_MODEL` | 可选 | `text-embedding-v4` | 1024 维，与现有集合兼容 |
| `RERANK_MODEL` | 可选 | `gte-rerank-v2` | 可换 `gte-rerank` 等 |
| `EMBEDDING_DIMENSION` | **不要改** | `1024`（默认） | 与 Milvus 维度强绑定 |

### 5.2 推荐模型

- **Embedding**：`text-embedding-v4`（1024 维，与现有 Milvus 集合完全匹配，中文电商语料表现好）。
- **LLM**：`qwen-plus`（默认，成本/质量均衡）；预算充足可上 `qwen-max`。
- **Rerank**：`gte-rerank-v2`（默认）。

### 5.3 配置步骤（等待用户在本地 `backend/.env` 操作）

1. 在 `backend/.env` 中填入 `DASHSCOPE_API_KEY=<真实密钥>`。
2. 将 `EMBEDDING_PROVIDER=local_hash` 改为 `EMBEDDING_PROVIDER=dashscope`。
3. **保持** `EMBEDDING_DIMENSION` 为 `1024`（默认，勿改），不要改动任何 Milvus 集合。
4. 重启后端容器使配置生效：`docker compose restart backend`（或 `docker compose up -d --force-recreate backend`）。
5. 确认健康接口 `GET /api/health` 的 `providers.llm/embedding/rerank.real_external_configured` 均为 `true`。
6. （推荐）对现有文档执行重新索引，使向量统一由 `text-embedding-v4` 生成（维度不变、不删数据）。
7. 进入真实模型验证阶段。

### 5.4 降级与回滚（已内置，保留）

- 任一 Provider 缺凭据或调用失败时：Embedding/LLM 抛 `ProviderBlocked` 显式阻断，Rerank 回退 `lexical_rerank` 并标记 `degraded`。
- 回滚：将 `EMBEDDING_PROVIDER` 改回 `local_hash` 并重启即可，无需改代码、无需删数据。

## 6. 审计结论

| 检查项 | 状态 |
|---|---|
| Embedding / LLM / Rerank 接口实现 | **PASS**（均已含真实调用路径） |
| `.env.example` ↔ `.env` ↔ `Settings` 映射 | **PASS**（字段一致） |
| 模型名与 API 协议 | **PASS**（OpenAI 兼容 + DashScope 原生，依赖齐备） |
| Embedding 维度兼容性（1024 vs 集合） | **PASS**（完全兼容，无需改维度） |
| 现有索引 profile 差异（需重索引） | **PARTIAL**（维度兼容，但旧向量为 local_hash，建议重索引） |
| 降级机制保留 | **PASS**（未改动） |
| 未修改代码 / 未写密钥 / 未付费调用 | **PASS**（遵守约束） |

**下一步**：等待用户在 `backend/.env` 配置凭据后，执行真实 DashScope 模型验证（LLM / Embedding / Rerank 最小真实调用 + 端到端问答闭环）。
