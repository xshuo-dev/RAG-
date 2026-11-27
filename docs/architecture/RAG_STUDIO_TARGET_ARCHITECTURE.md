# RAG Studio 目标架构

- 文档状态：架构基线，待下一阶段开发授权
- 编写日期：2026-11-27
- 基线 HEAD：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 设计目标：在保留现有 FastAPI + Vue 3 + SQLite + Milvus Lite 可运行链路的条件下，演进为可评测、可观测、可治理、可部署的专业级 RAG 平台
- 实施状态：本文件仅定义目标和迁移边界；除报告/文档外，本阶段未实施架构变更

## 1. 设计结论

| 项目 | 状态 | 结论 |
|---|---|---|
| 十个目标域覆盖 | **PASS** | Document Intelligence、Knowledge Processing、Hybrid Retrieval、Rerank、Agentic RAG、Graph RAG、RAG Evaluation、Observability、Security、Deployment 均有独立设计 |
| 与现有代码兼容 | **PASS** | 以现有 API、数据模型和本地运行方式为迁移起点，不要求一次性重写 |
| 当前实现成熟度 | **FAIL** | 当前为单机 RAG Demo，不是完整的专业级平台 |
| 真实端到端能力 | **BLOCKED** | 外部模型凭据缺失，当前不能验收真实问答质量 |
| 架构实施 | **NOT VERIFIED** | 本阶段未写业务代码，未进行容量和安全验收 |

## 2. 架构原则

| 原则 | 状态 | 要求 |
|---|---|---|
| 渐进演进 | **PASS** | 先模块化单体，再按瓶颈拆服务；禁止一次性重写 |
| 证据优先 | **PASS** | 每个回答、引用、检索命中和评测结果可追溯到文档版本与块 |
| 安全默认 | **PASS** | 租户/工作区隔离、最小权限、密钥不落仓库、不可信内容隔离 |
| 可替换模型 | **PASS** | Embedding、Rerank、LLM、解析器均通过接口抽象，禁止业务层绑定单一供应商 |
| 可评测 | **PASS** | 检索、重排、答案、引用和成本均进入评测闭环 |
| 可观测 | **PASS** | 每次请求形成端到端 trace，覆盖解析、检索、重排、生成和工具调用 |
| 可复现 | **PASS** | 配置、依赖、索引版本、模型版本、Prompt 版本、数据集版本可追踪 |
| 失败可恢复 | **PASS** | 外部依赖超时、限流、部分失败时支持降级、重试和人工接管 |
| 数据不丢失 | **PASS** | 入库、更新、删除采用事务/补偿与可重建索引设计 |
| 成本可控 | **PASS** | 按租户/知识域记录 token、调用次数、延迟与预算 |

## 3. 总体逻辑架构

```mermaid
flowchart TB
    U[Web / API Client] --> GW[API Gateway / BFF]
    GW --> ID[Identity & Policy]
    GW --> ING[Ingestion API]
    GW --> QRY[Query & Chat API]
    GW --> ADM[Admin & Evaluation API]

    ING --> Q[Task Queue / Outbox]
    Q --> DI[Document Intelligence Workers]
    DI --> KP[Knowledge Processing]
    KP --> OBJ[(Object Storage)]
    KP --> PG[(PostgreSQL: metadata, ACL, versions)]
    KP --> VDB[(Vector DB: dense + sparse)]
    KP --> GDB[(Graph Store)]
    KP --> IDX[(Index Manifest / Version Registry)]

    QRY --> QU[Query Understanding]
    QU --> RET[Hybrid Retrieval]
    RET --> VDB
    RET --> PG
    RET --> GDB
    RET --> RR[Rerank Service]
    RR --> CTX[Context Builder & Citation Guard]
    CTX --> AG[Agent Orchestrator]
    AG --> TOOLS[Tool Registry / Sandbox]
    AG --> LLMG[LLM Gateway]
    LLMG --> MODEL[External / Self-hosted Models]
    AG --> CACHE[(Semantic Cache)]

    ADM --> EVAL[RAG Evaluation]
    EVAL --> DATASET[(Evaluation Datasets)]
    EVAL --> QRY
    EVAL --> RET
    EVAL --> LLMG

    GW -. traces/metrics/logs .-> OBS[Observability]
    DI -. traces/metrics/logs .-> OBS
    RET -. traces/metrics/logs .-> OBS
    RR -. traces/metrics/logs .-> OBS
    AG -. traces/metrics/logs .-> OBS
    EVAL -. results .-> OBS
```

### 3.1 部署形态演进

| 阶段 | 状态 | 形态 | 目的 |
|---|---|---|---|
| 当前 | **PASS** | 单机 Uvicorn + Vue Dev Server + SQLite + Milvus Lite | 保留现有可运行基线 |
| 目标 L1 | **NOT VERIFIED** | 模块化单体 + PostgreSQL + Milvus Standalone + Redis + S3 兼容存储 | 单团队/单区域生产可用 |
| 目标 L2 | **NOT VERIFIED** | 独立 Ingestion、Retrieval、Agent、Eval Worker + 队列 | 隔离慢任务、独立扩缩容 |
| 目标 L3 | **NOT VERIFIED** | 多租户、多区域、Kubernetes、独立图谱与评测平台 | 企业级规模与治理 |

## 4. Document Intelligence

目标实现状态：**NOT VERIFIED**

### 4.1 组件

| 组件 | 职责 | 状态 |
|---|---|---|
| Upload Gateway | 流式接收、配额、MIME/magic 校验、病毒扫描、对象存储 | **NOT VERIFIED** |
| Parser Router | 按 MIME/扩展名/内容特征选择解析器 | **NOT VERIFIED** |
| Text Parser | TXT/Markdown/HTML 规范化 | **NOT VERIFIED** |
| PDF Parser | 文本型 PDF、页码、版面块、表格候选 | **NOT VERIFIED** |
| Office Parser | DOCX/PPTX/XLSX 段落、表格、图表说明 | **NOT VERIFIED** |
| OCR Adapter | 扫描件/图片 OCR，记录置信度 | **NOT VERIFIED** |
| Layout Analyzer | 标题层级、阅读顺序、多栏、页眉页脚、表格区域 | **NOT VERIFIED** |
| Normalizer | Unicode、空白、重复页眉、乱码修复 | **NOT VERIFIED** |
| Document Intelligence Evaluator | 解析覆盖率、OCR 置信度、空页率、表格召回 | **NOT VERIFIED** |

### 4.2 解析产物

```text
Document
  -> DocumentVersion
      -> ParsedDocument
          -> Block[] (heading / paragraph / table / figure / footnote)
              -> Chunk[] (text, offsets, page, layout, table metadata, ACL)
```

### 4.3 必须满足的门禁

| 门禁 | 状态 | 验收标准 |
|---|---|---|
| 文件大小/页数限制 | **NOT VERIFIED** | 超限在入口拒绝，不进入解析队列 |
| 内容类型识别 | **NOT VERIFIED** | 扩展名与 magic/MIME 不一致时拒绝或隔离 |
| 解析可重试 | **NOT VERIFIED** | 失败任务幂等重试并保留错误分类 |
| 解析质量记录 | **NOT VERIFIED** | 每个版本记录解析器、版本、页数、字符数、空页率 |
| 敏感信息治理 | **NOT VERIFIED** | 支持检测、标记、脱敏或隔离策略 |

## 5. Knowledge Processing

目标实现状态：**NOT VERIFIED**

### 5.1 处理流水线

```text
queued -> validated -> parsed -> normalized -> chunked
       -> enriched -> embedded -> indexed -> published
                                      \-> failed -> retry/dead-letter
```

### 5.2 知识模型

| 实体 | 关键字段 | 状态 |
|---|---|---|
| Workspace | tenant_id, workspace_id, plan, retention_policy | **NOT VERIFIED** |
| KnowledgeBase | kb_id, name, embedding_profile, index_profile, ACL | **NOT VERIFIED** |
| Document | current_version_id, lifecycle_state, owner | **NOT VERIFIED** |
| DocumentVersion | content_hash, source_uri, parser_version, status | **NOT VERIFIED** |
| Chunk | text, offsets, page, section_path, token_count, ACL | **NOT VERIFIED** |
| IndexManifest | embedding_model, dim, index_version, published_at | **NOT VERIFIED** |
| Entity | canonical_name, type, aliases, confidence | **NOT VERIFIED** |
| Relation | source, target, type, evidence_chunk_ids, confidence | **NOT VERIFIED** |

### 5.3 一致性策略

| 策略 | 状态 | 设计 |
|---|---|---|
| 原子发布 | **NOT VERIFIED** | 新版本完成全部索引后再切换 `published`，旧版本保留回滚窗口 |
| 幂等 | **NOT VERIFIED** | `document_version + chunker_version + embedding_profile` 作为幂等键 |
| 删除补偿 | **NOT VERIFIED** | 记录删除意图；向量、对象、图谱按可重试任务清理 |
| 索引重建 | **NOT VERIFIED** | 基于不可变原文和 manifest 重建，不依赖旧索引 |
| 版本与回滚 | **NOT VERIFIED** | 文档、chunk、embedding、图谱、Prompt 均版本化 |

## 6. Hybrid Retrieval

目标实现状态：**NOT VERIFIED**

### 6.1 查询流水线

```text
Query
  -> normalization
  -> intent/route classification
  -> optional rewrite / decomposition
  -> ACL + metadata filter compilation
  -> dense retrieval + sparse retrieval + graph retrieval
  -> fusion
  -> dedup / diversity
  -> rerank
  -> context budget + citation packing
```

### 6.2 检索策略

| 能力 | 状态 | 目标 |
|---|---|---|
| Dense | **NOT VERIFIED** | 多 Embedding profile，支持模型迁移和回滚 |
| Sparse/BM25 | **NOT VERIFIED** | 中英文分析器、同义词和停用词配置 |
| Fusion | **NOT VERIFIED** | RRF/加权融合可配置，记录每路候选 |
| 元数据过滤 | **NOT VERIFIED** | workspace、knowledge base、document、时间、标签、ACL |
| Query Rewrite | **NOT VERIFIED** | 规则 + 模型改写，保留原查询和改写依据 |
| Query Decomposition | **NOT VERIFIED** | 复杂问题拆分子查询并合并证据 |
| Multi-hop | **NOT VERIFIED** | Agent 触发多轮检索，记录检索轨迹 |
| Degradation | **NOT VERIFIED** | 稠密/稀疏/图谱单路失败可降级 |
| Diversity | **NOT VERIFIED** | MMR 或聚类去冗余 |
| Context Builder | **NOT VERIFIED** | token 预算、来源多样性、引用编号稳定 |

### 6.3 检索返回契约

每个候选至少包含：

```json
{
  "chunk_id": "stable-id",
  "doc_id": 1,
  "document_version": 3,
  "workspace_id": "ws_1",
  "score_dense": 0.82,
  "score_sparse": 0.64,
  "score_fused": 0.03,
  "score_rerank": 0.91,
  "text": "...",
  "page": 12,
  "section_path": ["售后", "退货"],
  "acl": ["role:member"],
  "trace_id": "..."
}
```

**NOT VERIFIED**：当前实现只返回 `text`、`doc_id`、融合分和重排文本，不能支撑细粒度引用、权限过滤与回归分析。

## 7. Rerank

目标实现状态：**NOT VERIFIED**

| 组件 | 目标 | 状态 |
|---|---|---|
| Rerank Gateway | 统一供应商/本地模型接口 | **NOT VERIFIED** |
| Provider Adapters | 百炼、本地 CrossEncoder、可选其他服务 | **NOT VERIFIED** |
| Batch Planner | 按 token、条数、超时分批 | **NOT VERIFIED** |
| Fallback | 主模型失败时使用次级模型或融合分排序 | **NOT VERIFIED** |
| Quality Gate | NDCG@K、MRR、人工相关性抽检 | **NOT VERIFIED** |
| Cost/Latency | 每批次 token、耗时、失败率、成本 | **NOT VERIFIED** |
| Versioning | 模型、Prompt（如适用）、配置版本 | **NOT VERIFIED** |

重排必须保留重排前后排名、分数和候选丢失原因，供评测与排障使用。

## 8. Agentic RAG

目标实现状态：**NOT VERIFIED**

### 8.1 编排状态机

```mermaid
stateDiagram-v2
    [*] --> Understand
    Understand --> Clarify: 信息不足
    Clarify --> Understand: 用户补充
    Understand --> Plan
    Plan --> Retrieve
    Retrieve --> Assess
    Assess --> Plan: 证据不足，重新规划
    Assess --> Retrieve: 需要更多证据
    Assess --> ToolCall: 需要外部工具
    ToolCall --> Assess
    Assess --> Answer: 证据充分
    Answer --> Validate
    Validate --> Answer: 引用/策略不合格
    Validate --> [*]: 通过
```

### 8.2 组件

| 组件 | 职责 | 状态 |
|---|---|---|
| Router | 判断直接回答、知识检索、图谱、工具或澄清 | **NOT VERIFIED** |
| Planner | 生成有限步骤计划与停止条件 | **NOT VERIFIED** |
| Retrieval Tool | 调用混合检索与重排 | **NOT VERIFIED** |
| Graph Tool | 实体/关系/路径查询 | **NOT VERIFIED** |
| Structured Tool | 受控 SQL/API/计算工具 | **NOT VERIFIED** |
| Memory | 会话、任务、用户偏好与纠偏，带 TTL 与隔离 | **NOT VERIFIED** |
| Sufficiency Judge | 基于证据判断是否可回答 | **NOT VERIFIED** |
| Citation Guard | 校验引用存在且支持关键陈述 | **NOT VERIFIED** |
| Human Escalation | 高风险或失败场景转人工 | **NOT VERIFIED** |
| Policy Engine | 工具白名单、参数约束、预算与风险级别 | **NOT VERIFIED** |

Agent 不得无限制自主循环。必须有最大步数、最大 token、最大耗时、工具白名单、幂等与审计。

## 9. Graph RAG

目标实现状态：**NOT VERIFIED**

### 9.1 图谱构建

```text
Chunks
  -> schema-constrained entity extraction
  -> entity resolution / alias merge
  -> relation extraction with evidence
  -> confidence scoring
  -> graph upsert + versioning
  -> community/topic summaries
```

### 9.2 图模型建议

| 节点/边 | 示例 | 状态 |
|---|---|---|
| Document/Chunk | 原文证据节点 | **NOT VERIFIED** |
| Entity | 产品、属性、政策、时间、组织、人物 | **NOT VERIFIED** |
| Relation | 适用、包含、冲突、替代、导致、引用 | **NOT VERIFIED** |
| Evidence | 关系指向 chunk/page/offset | **NOT VERIFIED** |
| Community | 主题/领域聚合 | **NOT VERIFIED** |

### 9.3 检索融合

- 实体链接后做 k-hop 邻域检索。
- 将图谱路径转换为可引用证据块。
- 与向量/BM25 候选按可解释权重融合。
- 图查询必须受 ACL、workspace 和关系类型白名单约束。

当前状态：**FAIL**。现有系统没有图谱、实体、关系或图检索实现。

## 10. RAG Evaluation

目标实现状态：**NOT VERIFIED**

### 10.1 评测分层

| 层级 | 指标 | 状态 |
|---|---|---|
| 解析 | 文本覆盖率、表格召回、OCR 置信度、空页率 | **NOT VERIFIED** |
| 切分 | 边界完整性、重复率、token 分布、上下文保留率 | **NOT VERIFIED** |
| 检索 | Recall@K、Precision@K、MRR、NDCG | **NOT VERIFIED** |
| Rerank | NDCG@K、MRR、排序稳定性、延迟/成本 | **NOT VERIFIED** |
| 生成 | Faithfulness、Answer Relevance、Completeness | **NOT VERIFIED** |
| 引用 | Citation Precision/Recall、支持度 | **NOT VERIFIED** |
| Agent | 任务成功率、工具调用正确率、步数、成本、人工接管率 | **NOT VERIFIED** |
| 性能 | P50/P95/P99、TTFT、QPS、错误率 | **NOT VERIFIED** |

### 10.2 评测治理

| 要求 | 状态 | 说明 |
|---|---|---|
| 数据集版本化 | **NOT VERIFIED** | 问题、答案、证据、标注人、版本不可变 |
| 分层抽样 | **NOT VERIFIED** | 文档类型、问题类型、语言、难度、租户 |
| 基线对比 | **NOT VERIFIED** | 模型/索引/Prompt 变更必须对比 |
| CI 门禁 | **NOT VERIFIED** | 指标下降超过阈值则阻止发布 |
| LLM-as-judge 校准 | **NOT VERIFIED** | 人工样本校准、提示版本化、偏差记录 |
| 成本评测 | **NOT VERIFIED** | 每次请求/每千问答成本 |

## 11. Observability

目标实现状态：**NOT VERIFIED**

### 11.1 遥测

| 信号 | 目标 | 状态 |
|---|---|---|
| Logs | JSON 结构化日志，含 request_id/trace_id/workspace/user/error_code | **NOT VERIFIED** |
| Metrics | 请求、阶段延迟、错误、召回数、token、成本、缓存命中 | **NOT VERIFIED** |
| Traces | API -> 查询理解 -> 检索 -> 重排 -> Agent -> LLM | **NOT VERIFIED** |
| Events | 文档生命周期、索引发布、权限变更、评测运行 | **NOT VERIFIED** |
| Audit | 登录、上传、删除、导出、权限、配置变更 | **NOT VERIFIED** |

### 11.2 SLO 示例

| SLO | 目标值 | 状态 |
|---|---|---|
| 健康检查可用性 | 99.9% | **NOT VERIFIED** |
| 检索阶段 P95 | < 500 ms（不含外部 LLM） | **NOT VERIFIED** |
| SSE 首 token P95 | 由模型供应商与部署区域决定，需基线化 | **NOT VERIFIED** |
| 5xx 率 | < 0.5% | **NOT VERIFIED** |
| 引用缺失率 | < 1% | **NOT VERIFIED** |
| 解析任务成功率 | > 99%（可识别格式） | **NOT VERIFIED** |

## 12. Security

目标实现状态：**NOT VERIFIED**

### 12.1 身份与权限

| 控制 | 目标 | 状态 |
|---|---|---|
| Identity | OIDC/SSO 优先，本地账号可保留为开发模式 | **NOT VERIFIED** |
| RBAC | platform_admin、workspace_admin、editor、viewer、auditor | **NOT VERIFIED** |
| ABAC | 知识域、文档标签、部门、数据级别 | **NOT VERIFIED** |
| 租户隔离 | 查询、缓存、向量、对象、图谱、评测全部带 workspace 边界 | **NOT VERIFIED** |
| Token | 短时 access token + refresh/rotation + 吊销 | **NOT VERIFIED** |
| 会话 | 设备、IP、风险、并发会话治理 | **NOT VERIFIED** |

### 12.2 数据与模型安全

| 控制 | 目标 | 状态 |
|---|---|---|
| Secrets | KMS/Vault/云 Secret Manager，环境变量只注入进程 | **NOT VERIFIED** |
| 文件安全 | 大小、MIME、病毒、压缩炸弹、隔离区 | **NOT VERIFIED** |
| Prompt Injection | 检索内容不可信标记、工具权限隔离、输出策略 | **NOT VERIFIED** |
| 数据泄漏 | DLP、PII 脱敏、缓存隔离、导出审批 | **NOT VERIFIED** |
| 工具安全 | 白名单、沙箱、参数校验、网络出口控制 | **NOT VERIFIED** |
| 审计 | 不可篡改、按租户保留、可导出 | **NOT VERIFIED** |
| 依赖安全 | SCA、SBOM、签名、高危阻断 | **NOT VERIFIED** |
| 安全测试 | SAST/DAST/渗透/越权/注入测试 | **NOT VERIFIED** |

### 12.3 默认口令基线

目标必须禁止生产环境使用 `admin/123456`。首次部署采用一次性管理员初始化流程或强制改密，**NOT VERIFIED**。

## 13. Deployment

目标实现状态：**NOT VERIFIED**

### 13.1 参考部署单元

| 单元 | 说明 | 状态 |
|---|---|---|
| `web` | Vue 静态资源 + 反向代理 | **NOT VERIFIED** |
| `api` | FastAPI BFF/核心 API | **NOT VERIFIED** |
| `worker-ingest` | 解析、切分、Embedding、索引 | **NOT VERIFIED** |
| `worker-eval` | 离线评测与报告 | **NOT VERIFIED** |
| `postgres` | 元数据、权限、版本、评测结果 | **NOT VERIFIED** |
| `milvus` | 稠密/稀疏向量 | **NOT VERIFIED** |
| `redis` | 队列辅助、限流、短缓存（不替代语义缓存） | **NOT VERIFIED** |
| `object-store` | 原始文件与解析产物 | **NOT VERIFIED** |
| `graph-store` | 实体、关系、证据 | **NOT VERIFIED** |
| `observability-stack` | 日志、指标、追踪、告警 | **NOT VERIFIED** |

### 13.2 环境与发布

| 要求 | 状态 | 说明 |
|---|---|---|
| dev/staging/prod 配置分离 | **NOT VERIFIED** | 禁止生产复用开发密钥 |
| 数据库迁移 | **NOT VERIFIED** | 每个版本可前进/回滚 |
| CI | **NOT VERIFIED** | lint、unit、integration、build、SCA、镜像扫描 |
| CD | **NOT VERIFIED** | 灰度、健康门禁、自动回滚 |
| 备份恢复 | **NOT VERIFIED** | RPO/RTO 目标与演练 |
| 灾难恢复 | **NOT VERIFIED** | 区域故障和多可用区策略 |
| 容量规划 | **NOT VERIFIED** | 按文档量、QPS、token、成本压测 |

## 14. 目标数据架构

### 14.1 权威数据与派生数据

| 数据 | 类型 | 存储建议 | 状态 |
|---|---|---|---|
| 原始文件 | 权威 | 对象存储 + 内容哈希 | **NOT VERIFIED** |
| 文档元数据/版本/ACL | 权威 | PostgreSQL | **NOT VERIFIED** |
| 会话与消息 | 权威 | PostgreSQL | **NOT VERIFIED** |
| Chunk 与引用血缘 | 权威/派生 | PostgreSQL + 索引 manifest | **NOT VERIFIED** |
| 稠密/稀疏向量 | 可重建派生 | Milvus | **NOT VERIFIED** |
| 图谱 | 可重建派生 | 图数据库或 PostgreSQL 图模型 | **NOT VERIFIED** |
| 语义缓存 | 可失效派生 | 向量缓存 + 版本/TTL | **NOT VERIFIED** |
| 评测集/结果 | 权威 | PostgreSQL + 对象存储 | **NOT VERIFIED** |
| Trace/Log/Metric | 运维数据 | 可观测平台 | **NOT VERIFIED** |

### 14.2 索引版本规则

每个 chunk 必须绑定：

```text
document_version
parser_version
chunker_version
embedding_profile
embedding_model_version
index_version
acl_version
```

没有这些字段的索引不能进入生产评测和发布门禁。

## 15. 当前模块到目标边界

| 当前模块 | 目标归属 | 迁移方式 | 状态 |
|---|---|---|---|
| `backend/app/api/*` | API/BFF | 保留路由，补充依赖注入与策略层 | **NOT VERIFIED** |
| `backend/app/services/loader.py` | Document Intelligence | 抽象 Parser interface，增加解析器 | **NOT VERIFIED** |
| `backend/app/services/document_service.py` | Knowledge Processing | 改为任务化、状态机、幂等 | **NOT VERIFIED** |
| `backend/app/services/embedding.py` | Embedding Provider | 抽象供应商接口、批处理、重试 | **NOT VERIFIED** |
| `backend/app/services/rag_service.py` | Retrieval Orchestrator | 拆检索、融合、上下文构建 | **NOT VERIFIED** |
| `backend/app/services/rerank.py` | Rerank Gateway | 增加后备与观测 | **NOT VERIFIED** |
| `backend/app/services/llm.py` | LLM Gateway | 增加流式标准化、超时、预算 | **NOT VERIFIED** |
| `backend/app/core/milvus.py` | Vector Store | 保留 Milvus 适配器，补充过滤和版本 | **NOT VERIFIED** |
| `backend/app/core/database.py` | Persistence | 引入 migration 和 repository | **NOT VERIFIED** |
| `frontend/src/api/chat.js` | Chat BFF Client | 保留 SSE 解析，增加取消/重连/事件版本 | **NOT VERIFIED** |
| `frontend/src/views/AdminKbView.vue` | Admin Console | 增加知识域、版本、任务、评测、权限视图 | **NOT VERIFIED** |

## 16. 关键运行时序

### 16.1 文档入库

```mermaid
sequenceDiagram
    participant U as User
    participant API as API
    participant OBJ as Object Store
    participant Q as Queue
    participant W as Ingest Worker
    participant PG as PostgreSQL
    participant V as Vector DB
    U->>API: upload(file, kb_id)
    API->>OBJ: stream object
    API->>PG: create document/version (uploaded)
    API->>Q: enqueue ingest job
    API-->>U: 202 + job_id
    Q->>W: ingest job
    W->>OBJ: read object
    W->>W: parse -> normalize -> chunk -> enrich
    W->>V: upsert vectors with version
    W->>PG: publish version + manifest
    W-->>API: status event
```

当前状态：**FAIL**。现有上传接口同步执行解析和 Embedding，无任务队列、版本和 202 状态。

### 16.2 问答

```mermaid
sequenceDiagram
    participant U as User
    participant API as API
    participant QP as Query Pipeline
    participant V as Retrieval
    participant R as Rerank
    participant A as Agent
    participant L as LLM Gateway
    U->>API: POST /chat (SSE)
    API->>QP: authorize + normalize
    QP->>V: hybrid retrieve with ACL
    V-->>QP: candidates + provenance
    QP->>R: rerank
    R-->>QP: ranked evidence
    QP->>A: plan/assess
    A->>L: stream answer with citations
    L-->>A: deltas
    A-->>API: sources + deltas + done/error
    API-->>U: SSE
```

当前状态：**BLOCKED**。SSE 与固定检索链路存在，但真实模型与完整证据契约未验收。

## 17. API 演进原则

| 原则 | 状态 | 要求 |
|---|---|---|
| 版本化 | **NOT VERIFIED** | 新接口使用 `/api/v1`；旧接口保留迁移窗口 |
| 事件版本 | **NOT VERIFIED** | SSE 事件包含 schema 版本，未知事件可忽略 |
| 幂等键 | **NOT VERIFIED** | 上传/任务/重试支持 request_id/idempotency_key |
| 可取消 | **NOT VERIFIED** | 长任务和 SSE 支持客户端取消并释放资源 |
| 错误契约 | **NOT VERIFIED** | 统一错误码，不泄露内部路径或供应商异常 |
| 引用契约 | **NOT VERIFIED** | 引用包含 chunk/version/page，能定位原文 |
| 权限契约 | **NOT VERIFIED** | workspace_id 从身份上下文注入，禁止客户端任意指定 |

## 18. 目标 RAG 质量门禁

发布一个 Embedding、索引、Rerank、Prompt 或 Agent 变更前，必须通过：

| 门禁 | 状态 | 最低要求 |
|---|---|---|
| 解析回归 | **NOT VERIFIED** | 固定文档集解析覆盖率和结构化质量不下降 |
| 检索回归 | **NOT VERIFIED** | Recall@K / NDCG 不低于基线 |
| 答案回归 | **NOT VERIFIED** | Faithfulness、完整性、引用准确率达到阈值 |
| 安全回归 | **NOT VERIFIED** | 越权、Prompt Injection、PII、上传攻击用例通过 |
| 性能回归 | **NOT VERIFIED** | P95 与成本不超过预算 |
| 可观测性 | **NOT VERIFIED** | 新链路具备 trace、指标、错误分类 |

## 19. 迁移边界与非目标

| 事项 | 状态 | 说明 |
|---|---|---|
| 本阶段架构落地 | **NOT VERIFIED** | 未实施 |
| 本阶段替换 SQLite | **PASS** | 明确禁止，未执行 |
| 本阶段替换 Milvus Lite | **PASS** | 明确禁止，未执行 |
| 本阶段修改业务流程 | **PASS** | 未执行 |
| 一次性微服务化 | **FAIL** | 明确不采用；应先模块化单体 |
| 无评测直接上 Agent/Graph | **FAIL** | 明确禁止；先建立评测与权限 |
| 用 Mock 证明模型能力 | **FAIL** | 明确禁止 |

## 20. 架构验收结论

**PASS**：目标架构文档已覆盖十个要求域，并给出数据、接口、安全和部署边界。

**FAIL**：当前代码尚未实现这些能力，不能把本文档视为实现完成。

**BLOCKED**：真实模型质量与端到端效果在凭据和评测集到位前无法验收。

**NOT VERIFIED**：所有目标组件、SLO、容量和安全门禁均需在后续阶段以真实验证补齐。
