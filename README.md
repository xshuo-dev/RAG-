# RAG Studio

<p align="center">
  <strong>面向知识密集型场景的 RAG / Agentic RAG 知识平台</strong>
</p>

<p align="center">
  从文档接入、知识加工、混合检索，到证据约束问答、Agent 工作流、评估与运行观测。
</p>

<p align="center">
  <a href="https://github.com/xshuo-dev/RAG-Studio/tree/fix/v2-provider-no-credit-mode">当前交付分支</a>
  ·
  <a href="reports/rc_final/RC_FINAL_MASTER_REPORT.md">RC Final 验收报告</a>
  ·
  <a href="docs/architecture/RAG_STUDIO_ARCHITECTURE.md">架构文档</a>
</p>

## 产品预览

以下截图来自仓库中的 RC Final 浏览器验收记录，展示当前版本的主要业务页面。

| Dashboard | Knowledge Bases |
| --- | --- |
| ![RAG Studio Dashboard](reports/rc_final/screenshots/01_dashboard.png) | ![Knowledge Bases](reports/rc_final/screenshots/02_knowledge_bases.png) |

| Retrieval Lab | Chat |
| --- | --- |
| ![Retrieval Lab](reports/rc_final/screenshots/05_retrieval.png) | ![Chat](reports/rc_final/screenshots/06_chat.png) |

| Agent Trace | Evaluation |
| --- | --- |
| ![Agent Trace](reports/rc_final/screenshots/07_agent_trace.png) | ![Evaluation](reports/rc_final/screenshots/08_evaluation.png) |

| Models | Observability |
| --- | --- |
| ![Models](reports/rc_final/screenshots/09_models.png) | ![Observability](reports/rc_final/screenshots/10_observability.png) |

更多页面截图： [完整截图目录](reports/rc_final/screenshots/)。

---

## 项目简介

RAG Studio 是一个可本地部署、模块化、可评估、可观测的 RAG / Agentic RAG 平台。它不只是将文档切块后交给模型回答，而是围绕知识数据生命周期和回答证据构建完整工作流：

1. 接入并解析多种文档。
2. 对文档进行 Chunking、Embedding 和索引管理。
3. 使用 Dense、BM25、Hybrid、RRF 等策略检索知识。
4. 通过 Rerank、上下文组装和多轮补检提高证据质量。
5. 由 Chat / Agent 基于检索证据组织回答，并保留引用与执行 Trace。
6. 使用离线评估、运行指标和 Provider 状态持续检查系统质量。

**核心原则：证据优先、能力可替换、结果可评估、过程可追溯、故障可降级。**

## 核心功能

| 模块 | 能力 |
| --- | --- |
| Dashboard | 知识库、文档、检索与运行状态概览 |
| Knowledge Bases | 知识库创建、管理与用户范围隔离 |
| Documents | 文档上传、解析、状态跟踪与生命周期管理 |
| Chunk Explorer | 查看切分结果、元数据和索引内容 |
| Retrieval Lab | Dense、BM25、Hybrid、RRF 与检索策略对比 |
| Chat | 面向知识库的问答、来源引用和会话管理 |
| Agent Trace | 查看规划、检索、补检、工具和回答过程 |
| Evaluation | 检索指标、确定性评估、Judge 接入与任务进度 |
| Models | Provider、模型、能力配置、Probe 和降级状态 |
| Observability | 请求、Token、延迟、成本、错误与持久化指标 |
| Settings / Admin | 系统配置、用户权限和管理功能 |

### RAG 与 Agent 能力

- 文档解析、Chunking、元数据与知识库范围控制。
- Dense / BM25 / Hybrid Retrieval、RRF 融合。
- Rerank 接口与 lexical 降级路径。
- Agent Planner、多轮检索、证据判断和受控工具调用。
- 引用溯源、Trace 与可解释的停止原因。
- 可选 Graph RAG，多跳知识扩展不应破坏基础 RAG。
- Embedding Profile 隔离与受保护的索引切换；空索引允许旁路切换，有活跃 Chunk 时阻止不安全切换。

### Evaluation 与 Observability

- 检索评估：Recall@K、Precision@K、MRR、NDCG 等。
- 生成评估：Faithfulness、Answer Relevancy、引用准确性等能力按实际 Provider 可用性启用。
- Provider Probe 历史持久化，记录状态、错误分类、HTTP 状态和延迟。
- HTTP、Probe、模型生成请求分开统计。
- Prompt / Completion / Total / Cached Tokens 分开记录；缺少真实 usage 时保留 UNKNOWN。
- 成本仅在配置单价时计算，不虚构未知成本。
- 指标持久化，支持服务重启后的历史查询。

## 技术架构

| 层次 | 技术 / 组件 |
| --- | --- |
| Frontend | Vue 3、Vite |
| Backend | Python、FastAPI |
| Relational Storage | SQLite、SQLAlchemy、Alembic |
| Vector Search | Milvus Lite |
| Retrieval | Dense、BM25、Hybrid、RRF、Rerank Adapter |
| Agent | Planner、Retrieval Agent、Tool Registry、Evidence Assembly |
| Model Providers | DeepSeek / DashScope 等 Provider Adapter；按能力独立配置 |
| Observability | Trace、Probe History、Metric Persistence、Token / Cost Accounting |
| Deployment | Docker Compose、Nginx |

架构按适配器边界隔离模型、Embedding、Reranker、向量存储和关系数据库。Provider 不可用时，系统应明确报告 BLOCKED / DEGRADED，并按设计降级；本地确定性实现不等同于云端模型能力。

## 当前状态与验收结果

当前 GitHub 交付基于 `fix/v2-provider-no-credit-mode` 分支。最近一次本地回归记录：

| 验收项 | 结果 |
| --- | --- |
| 后端 pytest | **245 passed** |
| Ruff | PASS |
| Frontend ESLint | PASS |
| Vitest | **6 passed** |
| Vite production build | PASS |
| Docker backend / frontend | Healthy |
| Nginx 上传限制 | 2 MB 请求到达应用鉴权层；26 MB 请求返回 413 |
| SSE 反向代理 | 5 个事件按序到达，未观察到 Nginx 缓冲 |
| Git 工作区 | 干净（推送时） |

RC Final 稳定性测试累计执行 30 + 60 + 30 分钟，共 12,921 个请求，报告错误数为 0。Docker 重启恢复、权限边界、日志脱敏和依赖审计详见 [RC Final 主报告](reports/rc_final/RC_FINAL_MASTER_REPORT.md) 及 [安全审计报告](reports/rc_final/SECURITY_AUDIT_REPORT.md)。

### Provider 能力边界

当前验收结论为 **CONDITIONAL GO**，不是完整云端 AI 生产就绪声明。

| 能力 | 当前状态 | 说明 |
| --- | --- | --- |
| 本地确定性 RAG | PASS | 可用于本地链路和回归验证 |
| DeepSeek LLM | BLOCKED | 最近真实请求返回 HTTP 402，账户额度不足 |
| DeepSeek Token usage | NOT VERIFIED | 尚无成功生成响应可验证真实 usage |
| 云端 Embedding | BLOCKED | DashScope Key 未配置；local_hash 属于降级实现，不是语义 Embedding |
| 云端 Rerank | BLOCKED | 无 DashScope Key，使用明确标记的 lexical 降级 |
| OCR | BLOCKED | 真实云端识别尚未验证 |
| LLM Judge | BLOCKED | 尚无可用 Judge Provider |

不会将 Mock、测试桩、local_hash 或 lexical 降级结果标记为真实模型成功。启用真实 Provider 前，需要配置对应服务凭据和额度，并执行真实调用验收。

## 快速开始

### 环境要求

- Windows / Linux / macOS
- Python 3.12（项目测试与容器基线）
- Node.js 24、npm
- Docker Desktop / Docker Engine（使用容器部署时）

### Docker Compose（推荐）

1. 克隆仓库并进入项目目录：

```bash
git clone https://github.com/xshuo-dev/RAG-Studio.git
cd RAG-Studio
git checkout fix/v2-provider-no-credit-mode
```

2. 复制环境变量模板：

```bash
# Windows PowerShell
Copy-Item backend/.env.example backend/.env

# Linux / macOS
cp backend/.env.example backend/.env
```

3. 生成强随机 JWT Secret，并写入 `backend/.env`：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

将生成值填入 `JWT_SECRET`。如需使用真实模型，再按 [配置说明](docs/operations/CONFIGURATION.md) 设置对应 Provider 的独立凭据。**不要将真实 Key 提交到 Git。**

4. 构建并启动：

```bash
docker compose up -d --build
```

5. 访问：

- 前端：<http://localhost:18080/>
- 后端健康检查：<http://localhost:8000/api/health>

首次启动管理员引导信息由本地数据目录生成。请按项目引导完成首次登录，随后立即修改初始凭据；不要将 bootstrap 凭据分享或提交到仓库。

### 本地开发

安装依赖并准备配置：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

分别在两个 PowerShell 终端启动：

```powershell
# 终端 1：后端
.\scripts\start-backend.ps1

# 终端 2：前端
.\scripts\start-frontend.ps1
```

前端开发地址通常为 <http://127.0.0.1:5173>，后端健康接口为 <http://127.0.0.1:8000/api/health>。端口和环境变量以 [部署手册](docs/operations/DEPLOYMENT.md) 与 [配置说明](docs/operations/CONFIGURATION.md) 为准。

## 测试与质量检查

后端：

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests migrations
```

前端：

```powershell
Set-Location frontend
npm ci
npm run lint
npm test
npm run build
```

真实 Provider 测试可能产生费用。未确认额度、价格和授权前，不要执行会触发真实生成、Embedding、Rerank、OCR 或 Judge 的调用。

## 项目文档

- [系统架构](docs/architecture/RAG_STUDIO_ARCHITECTURE.md)
- [项目路线图](docs/roadmap/RAG_STUDIO_ROADMAP.md)
- [V2 阶段映射](docs/roadmap/V2_PHASE_MAPPING.md)
- [配置说明](docs/operations/CONFIGURATION.md)
- [部署手册](docs/operations/DEPLOYMENT.md)
- [备份与恢复](docs/operations/BACKUP_RESTORE.md)
- [RC Final 主报告](reports/rc_final/RC_FINAL_MASTER_REPORT.md)
- [RC Final 任务矩阵](reports/rc_final/RC_FINAL_TASK_MATRIX.md)
- [Provider 能力状态](reports/rc_final/PROVIDER_READINESS_REPORT.md)
- [RAG 回归报告](reports/rc_final/RAG_REGRESSION_REPORT.md)
- [Soak Test 报告](reports/rc_final/SOAK_TEST_REPORT.md)
- [安全审计报告](reports/rc_final/SECURITY_AUDIT_REPORT.md)

## 截图目录

所有展示图均来自仓库已提交的浏览器验收截图：

- [Dashboard](reports/rc_final/screenshots/01_dashboard.png)
- [Knowledge Bases](reports/rc_final/screenshots/02_knowledge_bases.png)
- [Documents](reports/rc_final/screenshots/03_documents.png)
- [Chunk Explorer](reports/rc_final/screenshots/04_chunks.png)
- [Retrieval Lab](reports/rc_final/screenshots/05_retrieval.png)
- [Chat](reports/rc_final/screenshots/06_chat.png)
- [Agent Trace](reports/rc_final/screenshots/07_agent_trace.png)
- [Evaluation](reports/rc_final/screenshots/08_evaluation.png)
- [Models](reports/rc_final/screenshots/09_models.png)
- [Observability](reports/rc_final/screenshots/10_observability.png)
- [Settings](reports/rc_final/screenshots/11_settings.png)
- [Admin Center](reports/rc_final/screenshots/12_admin.png)

## 安全说明

- 不要提交 `.env`、API Key、JWT Secret、管理员初始口令、数据库文件或真实用户数据。
- 对外公开部署前，请完成 TLS、生产安全头、凭据管理、备份策略和访问控制配置。
- 请勿在公开 Issue、日志或截图中发布密钥、个人信息和真实业务数据。
- 生产环境部署前应重新执行安全审计和恢复演练。

## 发布状态

**当前状态：CONDITIONAL GO。** 本地工程质量、数据恢复、安全基线、前端完整性和本地 RAG 闭环已完成候选版本验收；真实云端 LLM、Embedding、Rerank、OCR 与 Judge 能力仍需有效凭据和额度进行真实端到端验证。

---

<p align="center">
  <strong>RAG Studio</strong><br/>
  Evidence-first · Modular · Evaluatable · Observable
</p>
