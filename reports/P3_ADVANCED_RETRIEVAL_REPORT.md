# P3 — Advanced Retrieval 阶段验收报告

- 报告日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 上游基线：P2 `cabb44d9cf17809fdc9863d2059067dc5107d89b`
- 本阶段提交：见 `git log --oneline --grep "feat(p3)"`
- 阶段状态：**PASS（本地可执行范围）/ PARTIAL（真实外部模型）**
- 真实外部调用：**BLOCKED**（无 `DASHSCOPE_API_KEY`）

## 1. 阶段目标

在 P1/P2 的版本化知识库之上建立可控、可解释、可降级的高级检索链路：

1. 查询规范化、同义词扩展、子问题拆分与意图识别。
2. Dense + Sparse（BM25）双通道检索，加权 RRF 融合。
3. 版本/知识库/文档范围过滤，禁止越权检索。
4. 去重与 MMR 多样性选择。
5. 真实 Rerank 网关 + 明确的本地降级。
6. 引用编号校验。
7. 按知识范围与 Embedding Profile 隔离的语义缓存。
8. SSE 输出真实 `sources`、`trace`、`degraded` 与 `citations`。
9. 独立检索 API：`POST /api/retrieval/search`。

## 2. 实施内容

| 模块 | 文件 | 说明 |
|---|---|---|
| 查询理解 | `backend/app/services/query_understanding.py` | 规范化、同义词、子查询、意图、检索改写 |
| 引用校验 | `backend/app/services/citations.py` | `[n]` 编号、越界引用、未引用来源 |
| 检索编排 | `backend/app/services/rag_service.py` | 双通道、加权 RRF、MMR、上下文、降级 trace |
| 授权范围 | `backend/app/services/retrieval.py` | 可访问 KB、就绪文档、活动版本、scope hash |
| 向量网关 | `backend/app/core/milvus.py` | 版本化 dense/sparse 检索、scoped cache、pymilvus 3.x 修复 |
| Rerank | `backend/app/services/rerank.py` | DashScope 真实调用；`lexical`/`none` 明确降级 |
| 问答链路 | `backend/app/api/chat.py` | 越权预校验、scoped cache、SSE trace/citations |
| 检索 API | `backend/app/api/retrieval.py` | 不调用 LLM 的授权检索接口 |
| LLM 闸门 | `backend/app/services/llm.py` | 缺少凭据时显式 `ProviderBlocked`，不伪造回答 |

### 2.1 检索流程

```text
question
  -> 规范化 / 同义词 / 子查询 / 意图
  -> 授权范围解析（KB -> ready 文档 -> active_version_id）
  -> 每个检索改写：
       dense(COSINE) + sparse(BM25)，均带 version_id/kb_id/doc_id 过滤
  -> 加权 RRF 融合
  -> 文本去重 + MMR
  -> Rerank（DashScope；失败则 lexical 降级并标记 degraded）
  -> 上下文拼装（页码/章节）
  -> 引用校验
  -> SSE / JSON 返回
```

### 2.2 安全边界

- `kb_ids` 必须是当前用户可访问知识库的子集，否则 HTTP 403。
- `doc_ids` 必须存在（否则 404）、属于可访问 KB（否则 403）、且已发布就绪（否则 409）。
- Milvus 查询强制带 `version_id in [...] and kb_id in [...]`，可选 `doc_id in [...]`。
- 只有 `Document.status == "ready"` 且 `active_version_id` 非空的文档参与检索。
- 语义缓存 key 同时包含 Embedding Profile、KB、版本、文档范围，避免跨模型/跨版本串缓存。
- 检索/缓存 trace 不包含 API Key、绝对文件路径或异常堆栈。

### 2.3 关键缺陷修复

在真实本地验证中发现并修复：

- **pymilvus 3.0.3 不兼容**：`MilvusClient.search(param=...)` 会与内部参数冲突，触发
  `TypeError: ... got multiple values for keyword argument 'param'`。已改用
  `search_params={...}`，并新增回归测试锁定该契约。
- MMR 的 relevance 使用收缩后 `pool.index()`，会随选择过程漂移；已改为固定原始排名。
- 缓存从全局向量缓存改为 scope hash 隔离，避免其他知识库或旧版本答案被命中。

## 3. 验证结果

### 3.1 自动化测试

| 项目 | 命令 | 结果 | 状态 | 证据 |
|---|---|---|---|---|
| Ruff | `..\.venv\Scripts\python.exe -m ruff check app tests` | All checks passed | **PASS** | `EV-M` |
| 后端测试 | `..\.venv\Scripts\python.exe -m pytest -q` | 67 passed | **PASS** | `EV-M/I` |
| 前端 ESLint | `npm run lint` | 通过 | **PASS** | `EV-M` |
| 前端 Vitest | `npm test` | 2 passed | **PASS** | `EV-M` |
| 前端构建 | `npm run build` | 成功 | **PASS** | `EV-I` |
| 前端依赖审计 | `npm audit --omit=dev --registry=https://registry.npmjs.org` | 0 vulnerabilities | **PASS** | `EV-I` |

> `npm audit` 默认镜像 `registry.npmmirror.com` 不实现审计端点；显式切换官方 registry 后通过。

新增测试覆盖：

- 子查询拆分、意图识别、同义词扩展。
- 加权 RRF 排序。
- MMR 在近重复候选下选择多样文本。
- 引用合法/越界/未引用统计。
- scope hash 对 KB/版本/文档/Embedding Profile 的隔离。
- scoped cache 的 filter 与写入字段。
- pymilvus 3.x `search_params` 回归。
- Rerank 外部失败降级 lexical。
- 越权 KB、越权文档、缺失文档。
- SSE `sources -> trace -> delta -> citations -> done` 顺序。
- 无证据时不调用 LLM。

### 3.2 真实本地集成（EV-I）

环境：Windows 本地，SQLite `0002`，Milvus Lite `rag_chunks_v2`，
`EMBEDDING_PROVIDER=local_hash`（明确为模拟向量，不是真实语义模型）。

现有文档 `id=1`：

| 版本 | 状态 | 活动版本 | Chunk |
|---|---|---|---|
| v1 | ready | 是 | 5 |
| v2 | ready | 否 | 1 |

真实 API 结果：

| 检查 | 结果 | 状态 |
|---|---|---|
| 管理员登录 | 200 | **PASS** |
| `POST /api/retrieval/search` | 200，5 条来源 | **PASS** |
| 来源版本 | 全部 `version_id=1` | **PASS** |
| 非活动 v2 被排除 | v2 有 1 个 chunk，但未出现在结果 | **PASS** |
| 页码/章节血缘 | `page=1` 已返回 | **PASS** |
| Rerank 无凭据 | 降级 lexical，`degraded=true`，warning 明确 | **PASS（降级）** |
| 真实 Rerank | `DASHSCOPE_API_KEY` 缺失 | **BLOCKED** |
| 真实 Embedding | 仅 `local_hash` | **BLOCKED** |

检索 trace 实际值（节选）：

```json
{
  "dense_hits": 10,
  "sparse_hits": 10,
  "fused_candidates": 5,
  "errors": [],
  "rerank_status": "fallback_lexical",
  "degraded": true,
  "scope": {"kb_ids": [1], "version_ids": [1], "resolved_doc_ids": [1]},
  "embedding_profile": "local_hash:v1:1024"
}
```

真实 SSE（`POST /api/chat`）：

| 事件 | 结果 | 状态 |
|---|---|---|
| `sources` | 返回 5 条 v1 来源 | **PASS** |
| `trace` | 包含 scope/retrieval/degraded/warnings | **PASS** |
| `delta` | 未产生伪造回答 | **PASS** |
| `error` | `provider_blocked`，`DASHSCOPE_API_KEY 未配置` | **BLOCKED（预期）** |

证据文件（仓库外，避免提交 JWT）：

- `E:\RAG-Studio-Backups\20261127-p3-evidence\sse-live.txt`

### 3.3 真实 Milvus 语义缓存隔离（EV-I）

直接对本地 Milvus Lite 执行：

1. 写入 scope `p3-verify-<random>` 的缓存。
2. 同 scope 查询命中，答案一致。
3. 不同 scope 查询未命中。
4. 仅删除本次随机 scope 的数据。

结果：

```text
hit_scope_ok True
other_scope_miss True
cleanup_done True
```

状态：**PASS**。

### 3.4 性能（本地，非生产结论）

同一进程预热后连续 5 次 `run_scoped_retrieval`：

```text
latency_ms [399.4, 6.4, 6.3, 6.3, 6.2]  median 6.3 ms
```

- 首轮 399.4 ms 为 jieba/Milvus 冷启动。
- 数据规模仅 6 个 chunk，**不能**作为生产容量结论。
- 真实外部 Rerank/Embedding 延迟：**BLOCKED**。
- 正式压测：**NOT VERIFIED**（P8/P10）。

## 4. 未完成与限制

| 项目 | 状态 | 原因 |
|---|---|---|
| DashScope 真实 Embedding | **BLOCKED** | 无凭据，未产生付费调用 |
| DashScope 真实 Rerank | **BLOCKED** | 无凭据 |
| 真实 LLM 回答与引用质量 | **BLOCKED** | 无凭据 |
| 语义缓存真实 LLM 答案命中 | **BLOCKED** | 无真实答案可缓存；缓存层本身已用真实 Milvus 验证 |
| 生产级 ANN 索引/大数据容量 | **NOT VERIFIED** | 当前为 Milvus Lite + 小数据量 |
| 前端 trace/citations 可视化 | **NOT VERIFIED** | P9 前端阶段实现 |
| 自动评测指标 | **NOT VERIFIED** | P6 阶段实现 |

## 5. 回滚方案

- 本阶段无数据库结构变更，无破坏性迁移。
- 回滚代码：`git revert <P3-SHA>` 或切回 P2 `cabb44d`。
- Milvus collection `rag_chunks_v2` 结构未变；新增 `semantic_cache_v2` 为独立 collection。
- 现有上传目录、SQLite 数据、历史备份均未删除或覆盖。

## 6. 验收结论

- 本地授权检索、版本隔离、混合召回、MMR、引用校验、降级与 trace：**PASS**。
- 真实外部 Embedding / Rerank / LLM：**BLOCKED**，未计入 PASS。
- 本阶段未伪造模型调用、未使用历史压测数据、未提交真实 API Key。
