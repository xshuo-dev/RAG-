# RAG Studio V2 — 项目结构审计报告

- 审计时间：2026-11-30
- 审计分支：`feat/v2-p0-p10` @ `3cb4d6b`
- 审计方式：只读（未修改代码、未提交、未推送、未动数据/卷）
- 结论口径：PASS / FAIL / PARTIAL / MISSING / NOT VERIFIED / BLOCKED

## 一、Git 基线

| 项 | 值 | 状态 |
|---|---|---|
| 当前分支 | `feat/v2-p0-p10` | PASS |
| 本地 HEAD | `3cb4d6b` | PASS |
| 本地 main | `721bd03` | PASS |
| origin/main | `721bd03` | PASS |
| 分支提交数 | 21 | PASS |
| 工作区状态 | 代码干净；仅 3 个未跟踪报告文件 | PASS |
| 是否丢弃本地提交 | 否 | PASS |
| 是否直接在 main 开发 | 否（开发分支独立） | PASS |

P0–P10 提交链完整（`2749aae` P0 … `34131b8` P10，`3cb4d6b` 收尾报告），预期基线 `34131b8` 包含在内。

## 二、目录结构

### 后端（`backend/app`，64 个 Python 文件）

```
app/
├── api/        # 7 个 router：auth, agent, chat, documents, observability, retrieval, stats
├── core/       # config, database, milvus, migrations, security, rate_limit, knowledge_scope, bootstrap, security_headers
├── services/   # embedding, llm, rerank, retrieval, document_intelligence, document_service,
│               # knowledge_processing, rag_service, citations, loader, query_understanding, graph_service
├── schemas/    # user, chat, document, document_intelligence, stats
├── models/     # user, chat, document, knowledge, graph, audit
├── agent/      # orchestrator, planner, answer, evidence, tools, graph_tool
├── evaluation/ # runner, metrics, schema
└── observability/ # metrics, tracing, audit, logs, middleware, context
```

- **无 `routers/` 目录**：任务书提到的 `routers/` 实际不存在，路由集中在 `app/api/`。状态：**如实记录（非缺陷，目录命名差异）**。
- 后端分层清晰，服务层（Agent/Graph/Evaluation/Document Intelligence/Knowledge Processing）均有实现。

### 前端（`frontend/src`，22 个文件）

```
src/
├── api/        # auth, chat, documents, observability, retrieval, stats, request
├── views/      # LoginView, ChatView, AdminKbView, RetrievalTestView（仅 4 个视图）
├── router/     # index.js（4 条路由）
├── stores/     # auth.js
├── components/ # HelloWorld.vue
├── utils/      # text.js, text.test.js
└── App.vue     # 仅 <router-view />
```

- 前端为 **4 视图 + 4 路由** 的单页应用，依赖 Element Plus + Pinia + Vue Router。

## 三、数据层

### SQLite 表（14 张）

| 文件 | 表 |
|---|---|
| user.py | users |
| chat.py | conversations, messages |
| document.py | documents |
| knowledge.py | workspaces, knowledge_bases, knowledge_base_members, document_versions, chunks, index_manifests |
| graph.py | graph_entities, graph_relations, graph_entity_chunks |
| audit.py | audit_events |

- 当前数据：documents=1、users=12、conversations=6、messages=6（来源 `/api/stats`）。
- **有表无接口**：`workspaces`/`knowledge_bases`/`knowledge_base_members`/`chunks`/`index_manifests` 等有数据模型，但无对应 HTTP API（见 API 审计）。状态：**PARTIAL（数据层已建，接口层缺失）**。

### Milvus Lite

- 集合目录 `backend/data/collections` 存在，`INDEX_COLLECTION=rag_chunks_v2`。
- 持久化目录 `backend/data/` 含 `app.db`、`milvus.db`、`uploads`、`backups`。状态：**PASS（持久化目录完整）**。

## 四、文档与运维资产

- `docs/architecture/`：6 份（ARCHITECTURE, DOCUMENT_INTELLIGENCE, RETRIEVAL_ENGINE, AGENTIC_RAG, RAG_EVALUATION, OBSERVABILITY, TARGET_ARCHITECTURE）。PASS
- `docs/roadmap/`：6 份（ROADMAP, IMPLEMENTATION_STATUS, PHASE_DEPENDENCY_MAP, ENGINEERING_GOVERNANCE, 等）。PASS
- `docs/operations/`：BACKUP_RESTORE, CONFIGURATION, DEPLOYMENT。PASS

## 五、依赖清单

- 后端 `requirements.txt`：22 个直接依赖（fastapi, sqlalchemy, milvus-lite, dashscope, langchain 等）。PASS
- 前端 `package.json`：vue, vue-router, pinia, element-plus, axios, @element-plus/icons-vue。PASS
- `package-lock.json` 与 `requirements.lock.txt` 存在。PASS

## 六、缺失/风险结构项

| 项 | 状态 | 说明 |
|---|---|---|
| Knowledge Base CRUD 接口 | MISSING | 有数据模型无 API |
| Evaluation HTTP 路由 | MISSING | 有服务无路由 |
| Models/Provider 接口 | MISSING | 无路由无前端 |
| Settings 接口 | MISSING | 无路由无前端 |
| Chunk 查询接口 | MISSING | 有 chunks 表无查询 API |
| Backup/Restore 接口 | MISSING | 有 docs 无 API |
| 目标页面路由（9 条） | MISSING | 见 UI 审计 |
| OCR 适配器 | BLOCKED | capabilities 显示 available=false |

## 七、结论

- 后端服务层与数据层结构完整，分层规范；**PASS**。
- 后端 API 层仅覆盖部分能力，多个服务层模块（KB/Eval/Chunk/Models/Settings/Backup）无 HTTP 入口：**PARTIAL**。
- 前端结构精简，真实页面仅 4 个，多数目标页面无路由无视图：**PARTIAL / MISSING**。
- 整体工程结构可维护、依赖锁定完整、Git 基线清晰：**PASS（结构层面）**。
