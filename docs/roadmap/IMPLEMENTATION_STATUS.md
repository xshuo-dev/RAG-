# RAG Studio V2 实施状态与现状差距矩阵

- 文档版本：V2-DRAFT-1
- 快照日期：2026-11-27
- 基线 HEAD：`d0d18e4`
- 远端基线：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 当前阶段：项目管理与 P0 设计
- 实施状态：**NOT VERIFIED**（P0-P10 业务实施均未开始）

> 历史说明：下方第 2–7 节记录的是治理阶段（`d12357a`）的基线差距，不再代表当前实施状态。
> 当前权威快照见本节“执行快照”。P10 最终验收时将整体重写本文件。

## 0. 执行快照（2026-11-27，P4 完成）

| 本次阶段 | 状态 | 代码 | 本地验证 | 真实外部调用 | 证据 |
|---|---|---|---|---|---|
| P0 工程治理与安全基线 | **PASS** | 已提交 `2749aae` | **PASS** | 不适用 | `reports/P0_ACCEPTANCE_REPORT.md` |
| P1 Document Intelligence | **PASS / PARTIAL** | 已提交 `e1a91d6` | **PASS** | **BLOCKED**（OCR） | `reports/P1_DOCUMENT_INTELLIGENCE_REPORT.md` |
| P2 Knowledge Processing | **PASS / PARTIAL** | 已提交 `cabb44d` | **PASS** | **BLOCKED**（真实 Embedding） | `reports/P2_KNOWLEDGE_PROCESSING_REPORT.md` |
| P3 Advanced Retrieval | **PASS / PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（Embedding/Rerank/LLM） | `reports/P3_ADVANCED_RETRIEVAL_REPORT.md` |
| P4 Agentic RAG | **PASS / PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（真实 LLM） | `reports/P4_AGENTIC_RAG_REPORT.md` |
| P5 Graph RAG（可选） | **PASS / PARTIAL** | 本阶段提交 | **PASS** | 不适用（不依赖真实模型） | `reports/P5_GRAPH_RAG_REPORT.md` |
| P6 RAG Evaluation | **PASS / PARTIAL** | 本阶段提交 | **PASS**（本地小语料） | **BLOCKED**（答案质量/Judge） | `reports/P6_EVALUATION_REPORT.md` |
| P7 Observability | **PASS / PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（真实 token/成本） | `reports/P7_OBSERVABILITY_REPORT.md` |
| P8 生产部署与安全 | **PASS / PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（真实模型调用） | `reports/P8_DEPLOYMENT_SECURITY_REPORT.md` |
| P9 前端产品完善 | **PASS / PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（真实 LLM/Rerank） | `reports/P9_FRONTEND_REPORT.md` |
| P10 最终验收 | **PARTIAL** | 本阶段提交 | **PASS** | **BLOCKED**（真实模型验证） | `reports/P10_FINAL_ACCEPTANCE_REPORT.md` |

当前统一口径：

- 真实外部模型能力：**BLOCKED**，不得计入 PASS。
- `local_hash` Embedding：**EV-S 模拟**，不是真实语义模型。
- P3 检索链路：本地 `EV-I` 已验证，外部 Rerank 为显式降级。
- 下一阶段按依赖进入 P6 Evaluation，再进入 P7 Observability。

## 1. 状态判定规则

| 状态 | 定义 |
|---|---|
| **PASS** | 有真实代码/运行/测试证据，且覆盖声明范围 |
| **PARTIAL** | 有基础实现，但存在关键缺口或验证不完整 |
| **FAIL** | 未实现或明显不满足要求 |
| **BLOCKED** | 被外部凭据、预算、环境或授权阻塞 |
| **NOT VERIFIED** | 未执行、未验证或证据不足 |

证据级别：

| 标签 | 含义 |
|---|---|
| `EV-D` | 设计文档 |
| `EV-M` | Mock/单元测试 |
| `EV-S` | 模拟/Stub |
| `EV-I` | 本地集成测试 |
| `EV-R` | 真实外部调用 |
| `NONE` | 无证据 |

## 2. 阶段状态

| 阶段 | 设计 | 代码实现 | 真实运行验证 | 当前状态 |
|---|---|---|---|---|
| P0 基线治理 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 等待批准 |
| P1 数据与权限 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P2 文档智能 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P3 知识处理 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P4 混合检索 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P5 重排与引用 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P6 评测 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P7 可观测 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P8 Agentic RAG | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P9 Graph RAG | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |
| P10 部署 | **PASS** | **NOT VERIFIED** | **NOT VERIFIED** | 未开始 |

说明：本表“设计 PASS”仅代表文档完成，不代表代码或真实能力。

## 3. 现状能力矩阵

### 3.1 平台与基础设施

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| Git 基线 | `main` + 本地审计提交 | **PASS** | `EV-I` | P0 |
| FastAPI | 应用可启动 | **PASS** | `EV-I` | 保持 |
| Vue 3 | 页面与构建 | **PASS** | `EV-I` | 保持 |
| SQLite | 表自动创建 | **PASS** | `EV-I` | P1 |
| Milvus Lite | 本地混合检索 | **PASS** | `EV-I` | P3/P4 |
| PostgreSQL | 无 | **FAIL** | `NONE` | P1 |
| 任务队列 | 无 | **FAIL** | `NONE` | P2/P3 |
| 对象存储 | 本地文件 | **PARTIAL** | `EV-I` | P2 |
| 容器化 | 无 | **FAIL** | `NONE` | P10 |
| CI/CD | 无 | **FAIL** | `NONE` | P0/P10 |
| 迁移体系 | 仅 `create_all` | **FAIL** | `EV-I` | P1 |
| 配置模板 | 无 `.env.example` | **FAIL** | `EV-I` | P0 |
| 依赖锁定 | Python 未锁定 | **FAIL** | `EV-I` | P0 |
| 可移植启动 | `start.bat` 写死路径 | **FAIL** | `EV-I` | P0 |

### 3.2 身份与权限

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 密码哈希 | bcrypt | **PASS** | `EV-M` | 保持 |
| JWT | HS256，12 小时 | **PASS** | `EV-M/I` | 保持/强化 |
| 角色 | admin/user | **PARTIAL** | `EV-I` | P1 |
| 默认管理员 | `admin/123456` | **FAIL** | `EV-I` | P0 |
| 刷新/吊销 | 无 | **FAIL** | `NONE` | P1 |
| 租户 | 无 | **FAIL** | `NONE` | P1 |
| 知识域 ACL | 无 | **FAIL** | `NONE` | P1 |
| 登录防爆破 | 无 | **FAIL** | `NONE` | P1 |
| 注册限流 | 无 | **FAIL** | `NONE` | P1 |
| 审计日志 | 无 | **FAIL** | `NONE` | P1/P7 |

### 3.3 Document Intelligence

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| TXT/MD | 文本读取 | **PASS** | `EV-M/I` | 保持 |
| PDF | pypdf 基础文本 | **PARTIAL** | `EV-I` | P2 |
| DOCX | 段落/表格文本 | **PASS** | `EV-I` | P2 |
| OCR | 无 | **FAIL** | `NONE` | P2 |
| 版面分析 | 无 | **FAIL** | `NONE` | P2 |
| 表格语义 | 无 | **FAIL** | `NONE` | P2 |
| MIME/magic | 无 | **FAIL** | `NONE` | P2 |
| 上传配额 | 无 | **FAIL** | `NONE` | P0/P2 |
| 敏感信息 | 无 | **FAIL** | `NONE` | P1/P2 |

### 3.4 知识处理与索引

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 文档记录 | 基础元数据 | **PASS** | `EV-I` | P3 |
| 文档版本 | 无 | **FAIL** | `NONE` | P1/P3 |
| Chunk 血缘 | 仅 doc_id/text | **FAIL** | `EV-I` | P3 |
| 原子入库 | 无 | **FAIL** | `EV-I` | P3 |
| 幂等 | 无 | **FAIL** | `NONE` | P3 |
| 删除补偿 | 基础删除 | **PARTIAL** | `EV-M` | P3 |
| 索引 manifest | 无 | **FAIL** | `NONE` | P3 |
| 索引重建 | 无 | **FAIL** | `NONE` | P3 |
| 文档回滚 | 无 | **FAIL** | `NONE` | P3 |

### 3.5 检索与重排

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| Dense | COSINE | **PASS** | `EV-I` | P4 |
| Sparse | BM25/jieba | **PASS** | `EV-I` | P4 |
| RRF | 固定 60 | **PARTIAL** | `EV-I` | P4 |
| 元数据过滤 | 无 | **FAIL** | `NONE` | P4 |
| ACL 过滤 | 无 | **FAIL** | `NONE` | P4 |
| Query Rewrite | 无 | **FAIL** | `NONE` | P4 |
| Query Decomposition | 无 | **FAIL** | `NONE` | P4 |
| 去重/多样性 | 前缀去重 | **PARTIAL** | `EV-M` | P4 |
| 降级 | 无 | **FAIL** | `NONE` | P4 |
| 语义缓存 | 全局 0.92 | **PARTIAL** | `EV-I` | P4 |
| Rerank | 百炼调用 | **BLOCKED** | `EV-D` | P5 |
| Rerank 备用 | 无 | **FAIL** | `NONE` | P5 |
| 引用验证 | 仅 Prompt 要求 | **FAIL** | `EV-D` | P5 |

### 3.6 问答与会话

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 会话列表 | 可用 | **PASS** | `EV-I` | 保持 |
| 消息存储 | 可用 | **PASS** | `EV-I` | P1 |
| 多轮历史 | 最近 6 条 | **PARTIAL** | `EV-M/D` | P5 |
| SSE 后端 | 有实现 | **PARTIAL** | `EV-D` | P5/P8 |
| SSE 前端解析 | 有实现 | **PARTIAL** | `EV-D` | P5/P8 |
| 真实 SSE 端到端 | 未验证 | **BLOCKED** | `NONE` | P5/P6 |
| 取消/重连 | 无 | **FAIL** | `NONE` | P5 |
| 引用展示 | 基础气泡 | **PARTIAL** | `EV-D` | P5 |
| Agent | 无 | **FAIL** | `NONE` | P8 |
| Graph RAG | 无 | **FAIL** | `NONE` | P9 |

### 3.7 评测与质量

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 检索评测 | 8 条 QA | **PARTIAL** | `EV-D` | P6 |
| 真实检索评测 | 未复跑 | **BLOCKED** | `NONE` | P6 |
| 答案忠实度 | 无 | **FAIL** | `NONE` | P6 |
| 引用指标 | 无 | **FAIL** | `NONE` | P6 |
| 数据集版本 | 无 | **FAIL** | `NONE` | P6 |
| Judge 校准 | 无 | **FAIL** | `NONE` | P6 |
| CI 质量门禁 | 无 | **FAIL** | `NONE` | P6 |
| Agent 评测 | 无 | **FAIL** | `NONE` | P8 |

### 3.8 可观测与运维

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 应用日志 | 默认日志 | **PARTIAL** | `EV-I` | P7 |
| 结构化日志 | 无 | **FAIL** | `NONE` | P7 |
| 指标 | 业务计数页 | **PARTIAL** | `EV-I` | P7 |
| Trace | 无 | **FAIL** | `NONE` | P7 |
| 成本观测 | 无 | **FAIL** | `NONE` | P7 |
| 告警 | 无 | **FAIL** | `NONE` | P7/P10 |
| 审计 | 无 | **FAIL** | `NONE` | P7 |
| 备份恢复 | 无演练 | **FAIL** | `NONE` | P1/P10 |

### 3.9 安全与供应链

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 仓库密钥 | 未发现真实 Key | **PASS** | `EV-I` | 保持 |
| JWT 弱密钥保护 | 有 | **PASS** | `EV-M` | 保持 |
| 默认弱口令 | 有 | **FAIL** | `EV-I` | P0 |
| CORS | 本地源白名单 | **PASS** | `EV-I` | P10 扩展 |
| 上传安全 | 弱 | **FAIL** | `EV-I` | P0/P2 |
| 前端依赖 | 3 high | **FAIL** | `EV-I` | P0 |
| Prompt Injection | 无防护 | **FAIL** | `NONE` | P1/P8 |
| 密钥管理 | `.env` 未建立 | **FAIL** | `EV-I` | P0/P1 |
| SBOM/SCA | 无 | **FAIL** | `NONE` | P0/P10 |

### 3.10 部署与容量

| 能力 | 现状 | 状态 | 证据 | 目标阶段 |
|---|---|---|---|---|
| 本地手工启动 | 可运行 | **PASS** | `EV-I` | 保持 |
| 一键启动 | 写死路径 | **FAIL** | `EV-I` | P0 |
| Docker | 无 | **FAIL** | `NONE` | P10 |
| Compose/K8s | 无 | **FAIL** | `NONE` | P10 |
| Nginx/TLS | 无 | **FAIL** | `NONE` | P10 |
| 健康探针 | 仅 `/api/health` | **PARTIAL** | `EV-I` | P10 |
| 容量测试 | 历史报告 | **NOT VERIFIED** | `EV-D` | P10 |
| 灾备 | 无 | **FAIL** | `NONE` | P10 |
| 灰度/回滚 | 无 | **FAIL** | `NONE` | P10 |

## 4. 证据现状

| 证据 | 状态 | 覆盖 |
|---|---|---|
| `EV-M` 单元测试 | **PASS** | 33 个测试 |
| `EV-I` 本地集成 | **PASS** | 后端启动、健康、登录、SQLite、Milvus |
| `EV-I` 前端构建/开发服务器 | **PASS** | Vite |
| `EV-S` 模拟外部故障 | **FAIL** | 未建立 |
| `EV-R` 真实 Embedding | **BLOCKED** | 无凭据 |
| `EV-R` 真实 Rerank | **BLOCKED** | 无凭据 |
| `EV-R` 真实 LLM/SSE | **BLOCKED** | 无凭据 |
| `EV-R` 真实压测 | **BLOCKED** | 无凭据/成本未批准 |

## 5. 主要差距矩阵

| 差距 | 业务影响 | 状态 | 优先阶段 |
|---|---|---|---|
| 配置不可复现 | 新环境难恢复 | **FAIL** | P0 |
| 默认弱口令 | 初始接管风险 | **FAIL** | P0 |
| 依赖不锁定 | 构建漂移 | **FAIL** | P0 |
| 无租户/ACL | 数据越权风险 | **FAIL** | P1 |
| 无版本/血缘 | 引用不可信、不可回滚 | **FAIL** | P1/P3 |
| 无 OCR/版面 | 文档覆盖窄 | **FAIL** | P2 |
| 无队列/原子发布 | 部分失败产生脏数据 | **FAIL** | P3 |
| 检索无过滤/降级 | 安全与稳定性不足 | **FAIL** | P4 |
| Rerank 无备用 | 外部依赖脆弱 | **FAIL** | P5 |
| 无答案/引用评测 | 无法证明质量 | **FAIL** | P6 |
| 无可观测/审计 | 难排障、难追责 | **FAIL** | P7 |
| 无 Agent 治理 | 不能安全扩展 | **FAIL** | P8 |
| 无图谱 | 多跳/关系问题弱 | **FAIL** | P9 |
| 无生产部署/灾备 | 不可上线 | **FAIL** | P10 |

## 6. 已完成但不等同于实施

| 项目 | 状态 | 说明 |
|---|---|---|
| 本地恢复审计 | **PASS** | 真实本地验证，见历史报告 |
| 依赖安装/构建/测试 | **PASS** | 历史基线证据 |
| V2 总体架构 | **PASS** | 本阶段文档 |
| V2 领域设计 | **PASS** | 文档 |
| P0 实施方案 | **PASS** | 文档，未执行 |
| P0 代码 | **NOT VERIFIED** | 未开始 |
| P1-P10 代码 | **NOT VERIFIED** | 未开始 |

## 7. 禁止误读

| 错误结论 | 状态 | 正确表述 |
|---|---|---|
| “架构已实现” | **FAIL** | 架构仅完成设计 |
| “33 测试通过等于 RAG 可用” | **FAIL** | 测试主要为 Mock，真实模型 BLOCKED |
| “历史 100 并发已验证” | **FAIL** | 历史材料 NOT VERIFIED |
| “P0 已完成” | **FAIL** | P0 仅完成方案设计 |
| “Agentic RAG 已具备” | **FAIL** | 当前是固定 Pipeline |
| “Graph RAG 已具备” | **FAIL** | 无任何图谱实现 |

## 8. 当前快照结论

**PASS**：现状、差距、证据和阶段状态已完整记录。

**FAIL**：当前系统仍不满足 V2 专业级目标。

**BLOCKED**：真实模型、真实评测和真实容量验证缺少凭据与预算。

**NOT VERIFIED**：所有 P0-P10 实施项均未开始。
