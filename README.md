# RAG Studio

**面向知识密集型场景的 RAG / Agentic RAG 平台**，以可验证的检索质量、可追溯的回答证据和可观测的运行过程为核心，逐步构建从文档接入、知识加工、混合检索到智能问答与 Agent 工作流的完整能力。

> 本仓库已完成 V2 工程治理与能力升级（P0–P10）。真实模型（LLM / Embedding / Rerank / OCR）需配置有效服务凭据后方可端到端验证，未配置时相关能力明确标记为 **BLOCKED**，不使用 Mock 冒充。

## 项目简介

RAG Studio 起源于一个基于电商知识库的问答系统。项目希望解决的不只是“从文档中找到一段文字并生成回答”，而是建立一套可扩展、可评估、可观测、可部署的知识增强应用基础设施。

核心设计原则：

- **证据优先**：回答尽可能绑定检索证据、来源文档和页码；证据不足时明确表达不确定性。
- **模块可替换**：解析器、Embedding、Reranker、LLM、向量存储和检索策略通过适配层解耦。
- **质量可量化**：使用固定评估集和检索 / 生成指标衡量变更效果，避免仅凭主观体验判断。
- **过程可观测**：记录请求链路、检索阶段、模型调用、Token、延迟、成本和错误信息，并对敏感数据脱敏。
- **渐进式演进**：优先稳定基础 RAG，再逐步引入 Agentic RAG 与 Graph RAG，避免无必要的整体重写。

## 当前技术基线

| 层次 | 当前实现 |
| --- | --- |
| 后端 | Python、FastAPI（含 Agent、Graph、评估、观测、部署模块） |
| 前端 | Vue 3 / Vite（问答、知识库管理、检索/Agent 测试台、可观测面板） |
| 关系数据 | SQLite（含版本化知识、图实体/关系、审计） |
| 向量检索 | Milvus Lite（嵌入式，随应用部署） |
| 检索能力 | 受 scope 约束的混合检索、可选 Graph 多跳扩展、降级回退 |
| API 能力 | 认证、文档/版本、检索、Agent、评估、观测、统计等管理接口 |
| 部署 | Docker Compose（backend + frontend + nginx 反代） |

当前后端测试基线 `219 passed`，前端 lint / Vitest / production build 通过。真实 Embedding / Rerank / LLM / OCR 端到端验证依赖有效凭据，配置前为 **BLOCKED**。

## 目标能力路线图

| 阶段 | 目标 | 主要内容 |
| --- | --- | --- |
| P0 | 工程治理 | 配置、安全、依赖锁定、测试与可复现构建 |
| P1 | Document Intelligence | PDF、DOCX、HTML 等文档解析与统一结构、上传安全 |
| P2 | Knowledge Processing | 智能分块、知识库管理、版本、增量索引与数据生命周期 |
| P3 | Advanced Retrieval | Dense、BM25、Hybrid、RRF、Rerank 与引用溯源 |
| P4 | Agentic RAG | Query Planner、多轮检索、证据判断、受控工具调用与停止条件 |
| P5 | Graph RAG | 实体关系抽取、知识图谱、多跳扩展（可选，故障回退基础 RAG） |
| P6 | RAG Evaluation | Recall@K、MRR、NDCG 等检索评估与回归门禁 |
| P7 | Observability | Trace、Token、延迟、成本、缓存与错误监控 |
| P8 | Production & Security | Docker、持久化、备份恢复、安全头与限流 |
| P9 | Frontend Productization | 知识库、文档版本、检索实验室、Chat、Trace 面板 |
| P10 | Final Acceptance | 全新环境安装、端到端流程、部署和恢复验收 |

阶段状态以各阶段验收报告和可复现测试证据为准。

## 目标架构

    Frontend / Product
      Dashboard · Knowledge Bases · Documents · Chat · Retrieval Lab · Trace
                             |
    Application / API
      Auth · User · Knowledge Base · Document · Chat · Agent · Evaluation
                             |
    RAG Core
      Document Intelligence -> Knowledge Processing
      Query Processing -> Retrieval -> Fusion -> Rerank
      Context Assembly -> Answer Generation
                             |
    Optional Agent & Graph
      Query Planner · Retrieval Agent · Tool Registry
      Entity / Relation Graph · Multi-hop Retrieval
                             |
    Infrastructure Adapters
      SQL · VectorStore · Embedding · Reranker · LLM
      File Storage · Observability · Evaluation

目标架构采用渐进式模块化设计。Graph RAG 作为可选能力，其故障不应影响基础 RAG。

## 质量与安全原则

- 所有阶段使用统一状态：PASS、FAIL、PARTIAL、BLOCKED、NOT VERIFIED。
- 严格区分真实 Provider 调用、集成测试、模拟测试和 Mock 测试。
- 不以 Mock 结果冒充真实模型调用，不以历史压测数据冒充当前性能结果。
- API Key、JWT Secret 等敏感配置不得提交到 Git。
- 文档、数据库和索引变更必须考虑备份、迁移、回滚及数据一致性。
- 每个阶段独立测试、审计、提交并保留回滚点。
- 开发工作使用 feature 分支；main 不作为直接开发分支。

## 快速开始

### 本地开发

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
# 生成并填入 JWT_SECRET（至少 32 位）
python -c "import secrets; print(secrets.token_urlsafe(48))"

Set-Location frontend
npm ci
Set-Location ..

.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```

- 前端：<http://127.0.0.1:5173>
- 健康接口：<http://127.0.0.1:8000/api/health>
- 首次管理员口令：`backend\data\bootstrap_admin.txt`（已 gitignore；登录后立即修改并删除）

### Docker 部署

```bash
# 在 backend/.env 配置 JWT_SECRET（>=32 位）与可选 DASHSCOPE_API_KEY
docker compose up -d --build

# 后端：http://127.0.0.1:8000/api/health
# 前端：http://127.0.0.1:18080
```

详见 [部署手册](docs/operations/DEPLOYMENT.md) 与 [备份恢复手册](docs/operations/BACKUP_RESTORE.md)。

## 验证

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests migrations

Set-Location ..\frontend
npm run lint
npm test
npm run build
```

真实 DashScope Embedding/LLM/Rerank 需要负责人提供凭据和预算。没有凭据时相关结果为 **BLOCKED**，本地确定性 provider 只能标记为模拟测试。

## 文档

- [恢复审计](reports/RESTORATION_AUDIT.md)
- [架构](docs/architecture/RAG_STUDIO_ARCHITECTURE.md)
- [路线图](docs/roadmap/RAG_STUDIO_ROADMAP.md)
- [阶段编号映射](docs/roadmap/V2_PHASE_MAPPING.md)
- [配置说明](docs/operations/CONFIGURATION.md)
- [部署手册](docs/operations/DEPLOYMENT.md)
- [备份与恢复](docs/operations/BACKUP_RESTORE.md)
- [最终发布报告](reports/FINAL_RELEASE_REPORT.md)
- [RC Final 主报告](reports/rc_final/RC_FINAL_MASTER_REPORT.md)
