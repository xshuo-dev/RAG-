# RAG Studio V2 总体架构与主任务书

- 文档版本：V2-DRAFT-1
- 状态：规划基线，等待项目负责人批准
- 编写日期：2026-11-27
- 项目目录：`E:\RAG-Studio`
- 远端：`https://github.com/xshuo-dev/RAG-.git`
- 远端 `main` 基线：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 本地恢复审计提交：`d12357a5cc28d1e264bc3ba9f4b2e5134ce159d1`
- 当前实施门槛：仅允许规划；P0 代码实施需项目负责人批准；P1-P10 禁止提前开发

## 1. 项目任务书

### 1.1 项目目标

RAG Studio V2 的目标是把现有可运行的本科级 RAG 问答系统，逐步升级为具备文档智能、知识治理、混合检索、重排、Agentic RAG、Graph RAG、评测、可观测性、安全和部署能力的专业级 RAG 平台。

| 目标 | 状态 | 说明 |
|---|---|---|
| 保留现有业务可用性 | **PASS** | 恢复审计确认本地非模型链路可运行 |
| 建立可复现工程基线 | **NOT VERIFIED** | P0 尚待批准实施 |
| 建立真实 RAG 质量评测 | **BLOCKED** | 外部模型凭据与评测预算未提供 |
| 支持 Agentic/Graph RAG | **NOT VERIFIED** | 当前没有实现，禁止提前开发 |
| 达到生产部署标准 | **NOT VERIFIED** | 当前为单机 Demo 形态 |

### 1.2 项目范围

| 范围内 | 状态 | 说明 |
|---|---|---|
| 文档智能与解析 | **NOT VERIFIED** | P2 设计范围 |
| 知识处理与索引生命周期 | **NOT VERIFIED** | P3 设计范围 |
| 混合检索与 Rerank | **NOT VERIFIED** | P4/P5 设计范围 |
| RAG Evaluation | **NOT VERIFIED** | P6 设计范围 |
| Observability | **NOT VERIFIED** | P7 设计范围 |
| Agentic RAG | **NOT VERIFIED** | P8 设计范围 |
| Graph RAG | **NOT VERIFIED** | P9 设计范围 |
| 部署与运维 | **NOT VERIFIED** | P10 设计范围 |

### 1.3 明确不在当前阶段范围内

| 非目标 | 状态 | 约束 |
|---|---|---|
| 直接开始 P0 代码修改 | **BLOCKED** | 必须等待批准 |
| 提前开发 P1-P10 | **BLOCKED** | 当前仅允许规划和设计 |
| 替换现有 SQLite/Milvus Lite | **BLOCKED** | 未经独立批准不得执行 |
| 大规模重构现有业务 | **BLOCKED** | 未在授权范围内 |
| 覆盖或删除恢复审计资料 | **BLOCKED** | 必须保留 |
| 推送远端 | **BLOCKED** | 必须等待项目负责人授权 |
| 用 Mock 证明真实模型能力 | **BLOCKED** | 禁止 |

## 2. 基线事实

| 项目 | 状态 | 证据 |
|---|---|---|
| 本地 HEAD | **PASS** | `d12357a5cc28d1e264bc3ba9f4b2e5134ce159d1` |
| 本地恢复审计提交存在 | **PASS** | `d12357a` 为当前 HEAD，包含 5 份审计/路线文档 |
| 远端 `main` | **PASS** | `cf951c3255f60f9dbf6505f2021a8cb70d50c3db` |
| 本地相对远端 | **PASS** | 本地领先 1 个提交，未推送 |
| 现有应用版本 | **PASS** | FastAPI `0.2.0` |
| 本地非模型链路 | **PASS** | 后端 33/33 测试、前端构建、健康检查、SQLite、Milvus Lite 已恢复验证 |
| 真实模型链路 | **BLOCKED** | DashScope 凭据、LLM/Embedding/Rerank Base URL 缺失 |
| 历史压测结论 | **NOT VERIFIED** | 本次未复跑，历史报告不可作为新基线 |

基线审计详见：

- `reports/RESTORATION_AUDIT.md`
- `reports/BASELINE_TEST_REPORT.md`
- `reports/MISSING_CAPABILITIES.md`

## 3. 当前架构与目标架构

### 3.1 当前架构

```mermaid
flowchart LR
    WEB[Vue 3 + Vite] --> API[FastAPI 单体]
    API --> SQL[(SQLite)]
    API --> ML[(Milvus Lite)]
    API --> LLM[百炼 LLM]
    API --> EMB[百炼 Embedding]
    API --> RR[百炼 Rerank]
```

| 项目 | 状态 | 结论 |
|---|---|---|
| 当前形态 | **PASS** | 单机单体，适合作功能基线 |
| 专业级能力 | **FAIL** | 缺少版本、权限、评测、观测、任务队列、部署治理 |
| 真实端到端 | **BLOCKED** | 外部模型不可调用 |

### 3.2 目标逻辑架构

```mermaid
flowchart TB
    CLIENT[Web / API Client] --> BFF[API / BFF]
    BFF --> POLICY[Identity & Policy]
    BFF --> INGEST[Ingestion]
    BFF --> QUERY[Query & Chat]
    BFF --> ADMIN[Admin / Eval]

    INGEST --> QUEUE[Task Queue]
    QUEUE --> DI[Document Intelligence]
    DI --> KP[Knowledge Processing]
    KP --> OBJ[(Object Store)]
    KP --> PG[(Metadata / ACL / Versions)]
    KP --> VDB[(Vector Store)]
    KP --> GDB[(Graph Store)]

    QUERY --> ROUTER[Query Router / Agent]
    ROUTER --> RET[Hybrid Retrieval]
    RET --> VDB
    RET --> PG
    RET --> GDB
    RET --> RERANK[Rerank Gateway]
    RERANK --> CTX[Context & Citation Builder]
    CTX --> LLMG[LLM Gateway]
    CTX --> CACHE[(Semantic Cache)]

    ADMIN --> EVAL[Evaluation Service]
    EVAL --> DATASET[(Evaluation Datasets)]
    EVAL --> RET
    EVAL --> LLMG

    BFF -.-> OBS[Observability]
    INGEST -.-> OBS
    RET -.-> OBS
    LLMG -.-> OBS
    EVAL -.-> OBS
```

目标架构的实施状态：**NOT VERIFIED**。本文件只定义边界和顺序。

## 4. 架构原则

| 原则 | 状态 | 强制要求 |
|---|---|---|
| 渐进演进 | **PASS** | 先模块化单体，按瓶颈拆服务 |
| 数据可追溯 | **PASS** | 回答可回溯到文档版本、页、块、索引版本 |
| 权限下推 | **PASS** | 租户/知识域/ACL 在检索层强制生效 |
| 模型可替换 | **PASS** | Embedding、Rerank、LLM 通过接口隔离供应商 |
| 真实证据优先 | **PASS** | 设计、模拟、集成、真实调用必须分开记录 |
| 评测先行 | **PASS** | 无评测基线不进入 Agent/Graph |
| 安全默认 | **PASS** | 最小权限、密钥隔离、不可信内容隔离 |
| 可观测 | **PASS** | 全链路 trace、阶段指标、成本与审计 |
| 可回滚 | **PASS** | 索引、模型、配置、迁移均保留回滚路径 |
| 无静默降级 | **PASS** | 外部依赖失败必须显式记录和告知 |

## 5. 十一个阶段与能力映射

| 阶段 | 目标 | 主文档 | 当前状态 |
|---|---|---|---|
| P0 | 基线、配置、安全、可复现、测试入口 | [P0 实施方案](../roadmap/P0_IMPLEMENTATION_PLAN.md) | **NOT VERIFIED** |
| P1 | 数据、租户、权限、迁移基础 | [实施状态](../roadmap/IMPLEMENTATION_STATUS.md) | **NOT VERIFIED** |
| P2 | Document Intelligence | [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md) | **NOT VERIFIED** |
| P3 | Knowledge Processing 与索引生命周期 | [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md) | **NOT VERIFIED** |
| P4 | Hybrid Retrieval | [RETRIEVAL_ENGINE.md](RETRIEVAL_ENGINE.md) | **NOT VERIFIED** |
| P5 | Rerank、上下文与引用 | [RETRIEVAL_ENGINE.md](RETRIEVAL_ENGINE.md) | **NOT VERIFIED** |
| P6 | RAG Evaluation | [RAG_EVALUATION.md](RAG_EVALUATION.md) | **NOT VERIFIED** |
| P7 | Observability 与运维 | [OBSERVABILITY.md](OBSERVABILITY.md) | **NOT VERIFIED** |
| P8 | Agentic RAG | [AGENTIC_RAG.md](AGENTIC_RAG.md) | **NOT VERIFIED** |
| P9 | Graph RAG | [RAG_STUDIO_ROADMAP.md](../roadmap/RAG_STUDIO_ROADMAP.md) | **NOT VERIFIED** |
| P10 | 部署与生产就绪 | [RAG_STUDIO_ROADMAP.md](../roadmap/RAG_STUDIO_ROADMAP.md) | **NOT VERIFIED** |

## 6. 目标数据架构

| 数据 | 权威性 | 目标存储 | 状态 |
|---|---|---|---|
| 原始文档 | 权威 | 对象存储 + 内容哈希 | **NOT VERIFIED** |
| 文档元数据/版本/ACL | 权威 | PostgreSQL | **NOT VERIFIED** |
| Chunk 与引用血缘 | 权威 | PostgreSQL + manifest | **NOT VERIFIED** |
| 向量 | 可重建 | Milvus/替代向量库 | **NOT VERIFIED** |
| 图谱 | 可重建 | 图数据库或 PostgreSQL 图模型 | **NOT VERIFIED** |
| 会话/消息 | 权威 | PostgreSQL | **NOT VERIFIED** |
| 评测集/结果 | 权威 | PostgreSQL + 对象存储 | **NOT VERIFIED** |
| 语义缓存 | 可失效 | 带持久化与版本隔离的缓存 | **NOT VERIFIED** |
| Trace/Logs/Metrics | 运维数据 | 可观测平台 | **NOT VERIFIED** |

每个索引必须绑定：

```text
workspace_id
knowledge_base_id
document_version
parser_version
chunker_version
embedding_profile
embedding_model_version
index_version
acl_version
```

缺失上述字段的索引不得进入生产评测或发布门禁。

## 7. API 与事件边界

| 边界 | 状态 | 设计 |
|---|---|---|
| 版本化 API | **NOT VERIFIED** | 新能力使用 `/api/v1`，旧 API 保留兼容窗口 |
| SSE 事件 | **NOT VERIFIED** | 事件带 schema 版本，支持 error/done/sources/citation |
| 长任务 | **NOT VERIFIED** | 上传返回任务 ID，状态可查询 |
| 取消 | **NOT VERIFIED** | SSE 与长任务支持取消和资源释放 |
| 幂等 | **NOT VERIFIED** | 上传、重试、发布使用幂等键 |
| 权限上下文 | **NOT VERIFIED** | workspace/user 由服务端身份注入 |
| 错误契约 | **NOT VERIFIED** | 统一错误码，不泄露内部路径/供应商异常 |

## 8. Security 安全架构

| 控制 | 目标 | 状态 |
|---|---|---|
| 身份 | OIDC/SSO 优先，开发环境可保留本地账号 | **NOT VERIFIED** |
| 授权 | RBAC + 知识域/标签 ABAC | **NOT VERIFIED** |
| 多租户 | 数据、缓存、索引、图谱、评测全部隔离 | **NOT VERIFIED** |
| Secrets | 本地 `.env`，CI/生产使用 Secret Manager | **NOT VERIFIED** |
| 管理员初始化 | 禁用固定默认口令 | **NOT VERIFIED** |
| 上传安全 | MIME/magic、大小、病毒、压缩炸弹、隔离 | **NOT VERIFIED** |
| Prompt Injection | 不可信内容标记、工具白名单、输出策略 | **NOT VERIFIED** |
| 审计 | 登录、上传、删除、导出、权限、配置变更 | **NOT VERIFIED** |
| 依赖安全 | SCA、SBOM、高危阻断 | **NOT VERIFIED** |

## 9. Deployment 部署架构

| 形态 | 状态 | 说明 |
|---|---|---|
| 本地开发 | **PASS** | 当前手工启动可运行 |
| 预发布 | **NOT VERIFIED** | 容器化与独立配置待建 |
| 生产 L1 | **NOT VERIFIED** | 模块化单体 + PostgreSQL + Milvus + 对象存储 |
| 生产 L2 | **NOT VERIFIED** | 独立 Ingestion/Retrieval/Agent/Eval Worker |
| 多租户/多区域 | **NOT VERIFIED** | 待业务规模证明后设计 |

## 10. 证据与验收分级

所有阶段必须使用以下证据标签：

| 标签 | 含义 | 可证明 | 不可证明 |
|---|---|---|---|
| `EV-D` | 设计/文档 | 方案完整性 | 代码实现或运行效果 |
| `EV-M` | Mock/单元 | 纯逻辑和编排 | 真实外部依赖 |
| `EV-S` | 模拟/Stub | 受控路径和故障分支 | 真实模型质量 |
| `EV-I` | 集成测试 | 本地真实组件协作 | 外部模型真实效果 |
| `EV-R` | 真实调用 | 真实供应商/模型行为 | 未覆盖场景 |

状态规则：

- **PASS** 只表示被对应证据实际覆盖。
- **PARTIAL** 表示能力存在但覆盖不完整。
- **FAIL** 表示未达到要求。
- **BLOCKED** 表示被外部条件明确阻塞。
- **NOT VERIFIED** 表示未执行或证据不足。
- 任何规划或 Mock 结果不得写成真实运行通过。

## 11. 成功指标

| 指标 | 状态 | 目标 |
|---|---|---|
| 文档解析成功率 | **NOT VERIFIED** | 可支持格式达到业务阈值 |
| 检索 Recall@K/NDCG | **NOT VERIFIED** | 建立基线并持续提升 |
| 答案忠实度 | **NOT VERIFIED** | 达到负责人批准阈值 |
| 引用准确率 | **NOT VERIFIED** | 关键陈述有有效证据 |
| 越权泄漏 | **NOT VERIFIED** | 0 |
| API 可用性 | **NOT VERIFIED** | 达到批准 SLO |
| P95 延迟与成本 | **NOT VERIFIED** | 在预算和 SLO 内 |
| 恢复演练 | **NOT VERIFIED** | RPO/RTO 达标 |

## 12. 当前差距摘要

| 差距 | 状态 | 对应阶段 |
|---|---|---|
| 缺少配置模板、依赖锁定、可移植脚本 | **FAIL** | P0 |
| 默认管理员弱口令、无审计日志 | **FAIL** | P0/P1 |
| 无租户、知识域、ACL、文档版本 | **FAIL** | P1 |
| 文档解析缺 OCR/版面/表格语义 | **FAIL** | P2 |
| 无索引生命周期与原子发布 | **FAIL** | P3 |
| 混合检索缺过滤、查询理解、降级 | **FAIL** | P4 |
| Rerank 无备用与质量门禁 | **FAIL** | P5 |
| 评测集过小、无答案/引用指标 | **FAIL** | P6 |
| 无结构化日志、指标、追踪 | **FAIL** | P7 |
| 无 Agentic RAG | **FAIL** | P8 |
| 无 Graph RAG | **FAIL** | P9 |
| 无容器、CI/CD、迁移、灾备 | **FAIL** | P10 |

## 13. 治理与停止条件

| 规则 | 状态 | 说明 |
|---|---|---|
| 不在 `main` 直接开发 | **PASS** | 当前文档工作在独立分支 |
| 不推送远端 | **PASS** | 未获得授权 |
| 不修改业务代码 | **PASS** | 当前仅新增文档 |
| 不进入 P1-P10 | **PASS** | 当前仅规划 |
| 不开始 P0 代码 | **PASS** | 等待批准 |
| 每阶段独立验收 | **PASS** | 见工程治理 |
| 保留恢复资料 | **PASS** | 未删除 |

**当前门禁：STOP。** 本阶段完成项目管理文档、依赖图、P0 实施方案、现状差距矩阵和风险清单后，必须等待项目负责人批准 P0。

## 14. 权威文档索引

| 文档 | 作用 |
|---|---|
| [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md) | 文档智能与知识处理 |
| [RETRIEVAL_ENGINE.md](RETRIEVAL_ENGINE.md) | 混合检索、重排、引用 |
| [AGENTIC_RAG.md](AGENTIC_RAG.md) | Agent 编排与工具治理 |
| [RAG_EVALUATION.md](RAG_EVALUATION.md) | 评测体系 |
| [OBSERVABILITY.md](OBSERVABILITY.md) | 日志、指标、追踪、审计 |
| [RAG_STUDIO_ROADMAP.md](../roadmap/RAG_STUDIO_ROADMAP.md) | P0-P10 路线图 |
| [IMPLEMENTATION_STATUS.md](../roadmap/IMPLEMENTATION_STATUS.md) | 现状与差距矩阵 |
| [PHASE_DEPENDENCY_MAP.md](../roadmap/PHASE_DEPENDENCY_MAP.md) | 阶段依赖 |
| [ENGINEERING_GOVERNANCE.md](../roadmap/ENGINEERING_GOVERNANCE.md) | 工程治理与验收制度 |
| [P0_IMPLEMENTATION_PLAN.md](../roadmap/P0_IMPLEMENTATION_PLAN.md) | P0 待批准实施方案 |
