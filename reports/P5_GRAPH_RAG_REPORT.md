# P5 Graph RAG（可选）验收报告

- 日期：2026-11-28
- 分支：`feat/v2-p0-p10`
- 提交前基线：`d20176c`（P4 Agentic RAG）
- 结论：**PASS / PARTIAL**
- 验收范围：可选图存储、确定性图构建、scoped 多跳扩展、Agent 集成、故障回退、删除清理、观测与测试。

## 1. 实施范围

| 能力 | 实现位置 | 状态 | 说明 |
|---|---|---|---|
| 图存储模型 | `backend/app/models/graph.py` | **PASS** | `graph_entities` / `graph_relations` / `graph_entity_chunks` 三表，含版本与 kb 约束。 |
| 图构建服务 | `backend/app/services/graph_service.py` | **PASS** | 确定性实体/关系抽取（词典 + 共现），不依赖 LLM；版本级幂等重建。 |
| 多跳扩展工具 | `backend/app/agent/graph_tool.py` | **PASS** | `GraphExpansionTool`，从检索实体出发按 `GRAPH_MAX_HOPS` 扩展并回连 chunk。 |
| Agent 集成 | `backend/app/agent/orchestrator.py` | **PASS** | 首次检索后触发一次图扩展，融合来源后重新评估证据。 |
| 发布触发构建 | `backend/app/services/document_service.py` | **PASS** | `_publish_staged` 发布后构建图；构建失败仅记 warning，不阻断发布。 |
| 删除清理 | `backend/app/services/document_service.py` | **PASS** | `remove_document` 逐版本清理图实体/关系/链接。 |
| 可选与回退 | `backend/app/core/config.py`、`graph_tool.py` | **PASS** | `GRAPH_ENABLED` 关闭即回退普通 RAG；图异常降级 `degraded=True` 且不抛出。 |
| 权限隔离 | `backend/app/agent/graph_tool.py` | **PASS** | 图查询严格受 `RetrievalScope`（kb_ids / version_ids）过滤，不越权。 |
| 观测 | `backend/app/agent/orchestrator.py` | **PASS** | 新增 `agent.tool.graph_expand` span，进入全链路 trace。 |
| 数据库迁移 | `backend/migrations/versions/0004_graph_rag.py` | **PASS** | revision `0004_graph_rag`，down_revision `0003_observability`，含完整 downgrade。 |

## 2. 关键设计约束（已落实）

- 图数据只从**已发布 active version** 的 chunks 构建，复用 `ChunkRecord.active`。
- 图能力为**可选模块**：`GRAPH_ENABLED`（默认 true）、`GRAPH_MAX_HOPS`（默认 2）、`GRAPH_MAX_CANDIDATES`（默认 20）。
- **图故障必须回退普通 Hybrid RAG**：任何异常记录 warning、`degraded=True`，不中断问答。
- 多跳检索严格绑定 `RetrievalScope`，不跨 kb / 版本越权。
- 文档删除清理对应图数据，避免孤立节点。
- 图构建为**确定性规则**，不调用 LLM，因此不因缺少真实模型凭据而阻塞。

## 3. 测试与真实运行证据

| 验证项 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 静态检查 | `..\.venv\Scripts\python.exe -m ruff check app tests migrations` | **PASS** | 无错误。 |
| 后端全量测试 | `..\.venv\Scripts\python.exe -m pytest -q` | **PASS** | `104 passed`（P4 基线 93 + P5 新增 11）。 |
| P5 专项测试 | `..\.venv\Scripts\python.exe -m pytest tests\test_graph_rag.py -q` | **PASS** | `11 passed`，覆盖抽取确定性、构建幂等、scope 隔离、多跳深度、禁用回退、故障降级、删除清理、发布构建。 |
| 数据库迁移 | `python -m alembic upgrade head` | **PASS** | `0003_observability -> 0004_graph_rag`，`alembic current` 为 `0004_graph_rag (head)`。 |
| 迁移前备份 | 复制 `backend/data/app.db` | **PASS** | 备份至 `E:\RAG-Studio-Backups\20261128-pre-p5-graph\app.db.pre-0004`。 |
| 后端启动 | `uvicorn app.main:app --port 8000` | **PASS** | `/api/health` 返回 `ok`，Milvus Lite 启动成功。 |
| 真实文档发布构建图 | `POST /api/documents`（上传售后政策样例） | **PASS** | 4 chunks 发布成功，图构建出 17 实体 / 107 关系 / 26 链接，实体含 `订单系统`(system)、`物流系统`(system)、`退换货`(concept)、`留存率`(metric) 等。 |
| 真实多跳扩展 | 直连 DB 调用 `GraphExpansionTool` | **PASS** | `seed=退换货` 扩展至 `配送`，`hops=1`，`degraded=False`，返回 3 个 scope 内来源。 |
| Agent 图集成 | `POST /api/agent/answer`（`doc_ids=[2]`） | **PASS** | `status=PASS`、`stop_reason=evidence_sufficient`、`answer_mode=extractive`，steps 含 `graph_expand`。 |
| 图观测 span | `GET /api/traces/{trace_id}` | **PASS** | 真实请求 trace 含 `agent.tool.graph_expand` span。 |
| 检索链路（外部 Rerank 阻塞） | `POST /api/retrieval/search` | **PARTIAL** | 返回 6 来源，`degraded=True`、warning `重排降级：ProviderBlocked`（无 Rerank 凭据）。 |
| 真实 LLM 回答 | `POST /api/agent/answer` | **BLOCKED** | 无有效 LLM 凭据，走抽取式回答；真实 LLM 调用未验证。 |

## 4. 状态判定

- 图构建、多跳扩展、scope 隔离、故障回退、删除清理、发布集成：**PASS**（含真实本地运行证据 `EV-I`）。
- 图能力不依赖真实模型凭据，故核心能力**未 BLOCKED**。
- 真实 Rerank 降级、真实 LLM 回答仍为 **BLOCKED**，与 P3/P4 口径一致，不得计入 PASS。
- 综合结论：**PASS / PARTIAL**。

## 5. 已知限制与后续

- 实体抽取为词典 + 共现规则，覆盖面受词表限制；后续可引入 LLM 实体抽取（可选，不阻塞当前能力）。
- 关系类型当前为 `co_occurs`，未做语义关系分类；如需要可扩展关系抽取（可选）。
- 图扩展未做持久化召回缓存，多跳遍历为实时查询；当前数据规模下性能充足。

## 6. 未修改范围

本阶段未删除旧文件、未替换数据库、未改变现有业务流程，图能力以**新增可选模块**方式接入，失败时自动回退普通 RAG。
