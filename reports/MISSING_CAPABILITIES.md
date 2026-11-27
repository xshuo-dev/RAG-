# RAG Studio 缺失能力清单

- 评估日期：2026-11-27
- 基线 HEAD：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 评估口径：以“可复现的专业级 RAG 平台”为目标，不把单机 Demo 能力视为生产能力
- 状态定义：
  - **PASS**：已存在且本次验证通过
  - **PARTIAL**：存在基础实现，但缺少关键能力或验证
  - **FAIL**：未实现或不满足要求
  - **BLOCKED**：受外部凭据或环境阻塞
  - **NOT VERIFIED**：存在材料但本次未独立验证

## 1. P0 运行与恢复阻塞项

| ID | 状态 | 缺失项 | 影响 | 证据 |
|---|---|---|---|---|
| G-01 | **FAIL** | 无 `.env.example` | 新环境无法知道必需变量和格式 | 仓库根目录/后端目录均无配置模板 |
| G-02 | **FAIL** | 无本地 `.env` | 默认配置校验拒绝启动 | `backend/app/core/config.py` 的 JWT 校验 |
| G-03 | **BLOCKED** | DashScope Key、LLM/Embedding/Rerank Base URL | 真实模型链路不可用 | 环境变量与 `.env` 均缺失 |
| G-04 | **FAIL** | `start.bat` 写死个人路径 | 一键启动不可移植 | `start.bat:8` |
| G-05 | **FAIL** | `cleanup.py` 写死旧磁盘路径 | 压测数据无法安全清理 | `backend/loadtest/cleanup.py:5` |
| G-06 | **FAIL** | Python 依赖未锁定 | 安装结果不可复现 | `backend/requirements.txt` 全部无版本 |
| G-07 | **FAIL** | pytest/locust 未声明 | 测试与压测环境无法按仓库恢复 | `requirements.txt` 不含测试/压测依赖 |
| G-08 | **FAIL** | README 缺少安装与配置说明 | 恢复依赖个人经验 | 根 README 仅 1 段概念介绍 |

## 2. 十个目标域的能力差距

### 2.1 Document Intelligence

当前状态：**PARTIAL**

已有：

- TXT/Markdown 文本读取与 UTF-8/GBK 回退。
- PDF 基础文本抽取。
- DOCX 段落与表格单元格文本抽取。
- 固定长度递归切分，支持中文分隔符。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| OCR | **FAIL** | 扫描 PDF、图片与扫描件不可处理 |
| 版面分析 | **FAIL** | 标题、表格、页眉页脚、多栏、阅读顺序未建模 |
| 表格语义抽取 | **FAIL** | DOCX 仅拼接单元格文本，PDF 表格无结构化输出 |
| 文件类型检测 | **FAIL** | 主要依赖扩展名，未做 MIME/magic 校验 |
| 超限保护 | **FAIL** | 无文件大小、页数、解析时间、压缩炸弹限制 |
| 去重与近重复检测 | **FAIL** | 仅有检索结果文本前缀去重 |
| 文档版本 | **FAIL** | 更新文档只能新增/删除，无版本链 |
| 块级血缘 | **PARTIAL** | 保留 `doc_id` 与块文本，无页码、段落、版式坐标、字符区间 |
| PII/敏感信息处理 | **FAIL** | 无检测、脱敏或隔离策略 |
| 解析质量评估 | **FAIL** | 无解析成功率、文本覆盖率、空页率等指标 |

### 2.2 Knowledge Processing

当前状态：**PARTIAL**

已有：

- 文档记录、块数量、状态和错误信息。
- Embedding 后写入 Milvus。
- 简单文档删除和向量删除。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 文档/知识域/租户元数据 | **FAIL** | 只有文件名、类型、大小和状态 |
| 元数据抽取与规范化 | **FAIL** | 无标题、作者、日期、产品、标签、权限等字段 |
| 知识加工流水线状态机 | **PARTIAL** | 仅 `ready/failed`，缺少 `queued/parsing/chunking/embedding/indexing` |
| 原子入库 | **FAIL** | 部分失败可能留下半成品文件和向量 |
| 幂等重试 | **FAIL** | 无任务 ID、重试策略、死信队列 |
| 文档更新与重新索引 | **FAIL** | 无版本化更新 |
| 知识生命周期 | **FAIL** | 无生效/过期/归档/软删除 |
| 实体与术语词典 | **FAIL** | 无领域实体、别名和同义词管理 |
| 知识质量规则 | **FAIL** | 无空块、低信息块、重复块、敏感内容规则 |

### 2.3 Hybrid Retrieval

当前状态：**PARTIAL**

已有：

- 1024 维稠密向量。
- jieba 分析器与 BM25 稀疏向量。
- Milvus `hybrid_search` + RRF。
- 8 路召回、4 路最终上下文。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 元数据过滤 | **FAIL** | 不支持按知识域、文档、时间、ACL 过滤 |
| 多租户/权限过滤 | **FAIL** | 所有已入库块对所有问答用户可见 |
| Query Understanding | **FAIL** | 无查询改写、扩展、澄清、意图分类 |
| 子查询与多跳检索 | **FAIL** | 单次查询单轮召回 |
| 时间/数值/实体条件检索 | **FAIL** | 无结构化条件解析 |
| 检索参数可配置 | **PARTIAL** | TopK 为代码常量，无按知识库/请求配置 |
| 召回融合策略 | **PARTIAL** | 固定 RRF(60)，无可配置权重和 A/B 能力 |
| 去重与多样性 | **PARTIAL** | 前 50 字符去重，无 MMR/聚类多样性 |
| 检索失败降级 | **FAIL** | 无稀疏/稠密单路降级或超时熔断 |
| 召回质量评测 | **PARTIAL** | 有 8 条 HitRate/MRR 脚本，缺少数据集治理 |

### 2.4 Rerank

当前状态：**PARTIAL**

已有：

- 调用 `gte-rerank-v2` 的原生 HTTP 实现。
- 取 Top N 文本构造引用上下文。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 本地 Rerank 兜底 | **FAIL** | 外部服务失败时无备用模型/规则 |
| 超时、重试、熔断 | **FAIL** | 单次请求失败直接传播 |
| 批次与长度控制 | **FAIL** | 无 token 预算和分批策略 |
| 重排质量评测 | **FAIL** | 无 NDCG/MRR/人工相关性标注 |
| 模型版本治理 | **FAIL** | 模型名仅为配置，无模型卡、版本或回滚 |
| 成本与延迟指标 | **FAIL** | 无按阶段统计 |
| 跨语言 Rerank | **NOT VERIFIED** | 未测试 |

### 2.5 Agentic RAG

当前状态：**FAIL**

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| Agent 规划器 | **FAIL** | 只有固定“检索—重排—回答”流水线 |
| 查询路由 | **FAIL** | 无知识库/工具/直接回答路由 |
| 自我反思与充分性判断 | **FAIL** | 无“检索是否足够”的判定节点 |
| 多轮工具调用 | **FAIL** | 无工具注册、调用、回退与审计 |
| 澄清提问 | **FAIL** | 无法主动向用户追问缺失信息 |
| 记忆 | **FAIL** | 只有会话消息，无长期用户/任务记忆 |
| 状态机/工作流 | **FAIL** | 无 LangGraph 等显式状态与检查点 |
| 失败恢复 | **FAIL** | 无重规划、超时中止、人工接管 |
| 引用约束与答案校验 | **PARTIAL** | Prompt 要求引用，但无程序化校验 |

### 2.6 Graph RAG

当前状态：**FAIL**

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 实体/关系抽取 | **FAIL** | 无 NER、关系抽取或 schema 约束 |
| 图谱存储 | **FAIL** | 无 Neo4j/Nebula/图数据库或关系图模型 |
| 实体消歧与合并 | **FAIL** | 无别名、同义词、实体链 |
| 图社区/主题摘要 | **FAIL** | 无社区检测和摘要 |
| 图谱与向量混合检索 | **FAIL** | 无图遍历、路径排序或 GraphRAG 融合 |
| 证据可追溯 | **FAIL** | 无实体/关系到原文块的证据链 |
| 图谱版本 | **FAIL** | 无图 schema 与版本治理 |

### 2.7 RAG Evaluation

当前状态：**PARTIAL**

已有：

- 8 条固定 QA 的 HitRate 与 MRR 脚本。
- 压测脚本记录 TTFB 与总延迟。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 数据集版本化 | **FAIL** | QA 硬编码在脚本中 |
| 检索指标 | **PARTIAL** | 仅 HitRate/MRR；无 Recall@K、NDCG、MAP |
| 答案忠实度 | **FAIL** | 无 Faithfulness、Answer Relevance、Context Precision/Recall |
| 引用准确率 | **FAIL** | 无引用支持度校验 |
| 幻觉检测 | **FAIL** | 无 |
| 回归门禁 | **FAIL** | 无 CI 阈值，无历史基线与趋势 |
| 人工标注流程 | **FAIL** | 无标注规范、抽样、复核 |
| 分桶分析 | **FAIL** | 无按语言、文档类型、问题类型、租户分析 |
| LLM-as-judge 治理 | **FAIL** | 无评审模型、提示版本、偏差校准 |
| 性能/成本评测 | **PARTIAL** | 历史压测数据存在，本次未复现 |

### 2.8 Observability

当前状态：**FAIL**

已有：

- FastAPI/Uvicorn 默认控制台日志。
- 管理端计数统计和缓存命中率。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 结构化日志 | **FAIL** | 无统一 JSON 日志、request_id、user_id、trace_id |
| 指标 | **FAIL** | 无 Prometheus/OpenTelemetry 指标 |
| 分布式追踪 | **FAIL** | 无检索、重排、LLM 阶段 span |
| LLM 调用观测 | **FAIL** | 无 token、延迟、错误、成本、模型版本记录 |
| RAG 阶段质量指标 | **FAIL** | 无召回数、重排变化、上下文 token、引用率 |
| 错误分类与告警 | **FAIL** | 无告警规则与 SLO |
| Dashboard | **PARTIAL** | 只有业务计数页，不是运维可观测平台 |
| 审计追踪 | **FAIL** | 无不可篡改操作流水 |
| 数据漂移/索引健康 | **FAIL** | 无 |

### 2.9 Security

当前状态：**PARTIAL**

已有：

- bcrypt 密码哈希。
- JWT Bearer 鉴权。
- admin/user 基础角色判断。
- 文档管理仅 admin。
- JWT 弱密钥启动保护。
- 问答按用户限流。
- 本地上传文件名使用 basename。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| Secrets 管理 | **FAIL** | 依赖明文 `.env`，无 Vault/KMS/云密钥服务 |
| 默认弱口令治理 | **FAIL** | 默认 `admin/123456` |
| 登录防爆破 | **FAIL** | 无失败锁定、退避、验证码或风险评分 |
| 注册防滥用 | **FAIL** | 无独立限流和邀请机制 |
| Token 刷新与吊销 | **FAIL** | 无 refresh token、jti 黑名单或会话版本 |
| RBAC/ABAC | **PARTIAL** | 仅 admin/user；无知识域级 ACL |
| 多租户隔离 | **FAIL** | 单一全局知识库 |
| 文件安全 | **FAIL** | 无大小、类型内容嗅探、病毒扫描、隔离存储 |
| Prompt Injection 防护 | **FAIL** | 未隔离不可信检索内容，无策略检测 |
| 输出安全 | **FAIL** | 无敏感信息、越权内容、引用伪造检测 |
| 审计日志 | **FAIL** | 无关键操作日志 |
| 依赖漏洞治理 | **FAIL** | 前端 audit 3 个 high |
| CSRF/CSP/安全响应头 | **FAIL** | 未配置生产级安全头；JWT 存 localStorage |
| 备份与恢复演练 | **FAIL** | 无 |

### 2.10 Deployment

当前状态：**FAIL**

已有：

- `start.bat` 手工启动。
- Vite 开发代理。
- 单进程 SQLite + Milvus Lite。

缺失：

| 能力 | 状态 | 说明 |
|---|---|---|
| 可移植启动脚本 | **FAIL** | 硬编码个人路径 |
| Dockerfile | **FAIL** | 不存在 |
| Compose/Kubernetes | **FAIL** | 不存在 |
| 生产反向代理 | **FAIL** | 无 Nginx/Caddy/Traefik 配置 |
| 数据库迁移 | **FAIL** | 无 Alembic |
| 配置分环境 | **FAIL** | 无 dev/staging/prod 配置模板 |
| CI/CD | **FAIL** | 无 workflow |
| 制品与版本 | **FAIL** | 无 release tag、镜像标签或 SBOM |
| 健康/就绪探针 | **PARTIAL** | 仅 `/api/health`，不检查依赖 |
| 水平扩展 | **FAIL** | 进程内限流、SQLite、Milvus Lite、同步外部调用限制扩展 |
| 备份/恢复 | **FAIL** | 无 |
| 容量与成本规划 | **FAIL** | 历史报告不足以作为生产容量证明 |
| 灰度/回滚 | **FAIL** | 无 |
| 数据迁移演练 | **FAIL** | 无 |

## 3. 测试能力差距

| 测试域 | 状态 | 缺口 |
|---|---|---|
| 后端单元测试 | **PASS** | 33 个通过 |
| API 集成测试 | **FAIL** | 无 TestClient 级注册/登录/上传/删除/问答测试 |
| SSE 集成测试 | **FAIL** | 无事件顺序、断连、错误、取消测试 |
| 数据库迁移测试 | **FAIL** | 无迁移体系 |
| 向量检索集成测试 | **PARTIAL** | 只有 Milvus 冒烟，无业务数据集回归 |
| 文档解析回归 | **PARTIAL** | 基础 TXT/DOCX/空 PDF，无真实 PDF/OCR 样本集 |
| 前端单元测试 | **FAIL** | 无 |
| 前端 E2E | **FAIL** | 无 Playwright/Cypress |
| 安全测试 | **FAIL** | 无认证绕过、越权、上传、注入、依赖门禁 |
| 性能测试 | **PARTIAL** | 有 Locust 脚本和历史结果，未形成可复现基线 |
| 可用性/故障注入 | **FAIL** | 无外部服务超时、限流、断网、部分失败测试 |

## 4. 数据与运维差距

| 项目 | 状态 | 缺口 |
|---|---|---|
| 样例知识 | **PASS** | 4 个中文样例文件 |
| 评测集 | **PARTIAL** | 8 条硬编码 QA，规模不足以回归 |
| 合成/标注数据治理 | **FAIL** | 无 |
| 索引重建 | **FAIL** | 无独立重建工具和进度 |
| 文档删除一致性 | **PARTIAL** | 有向量/DB/文件删除流程，无补偿与审计 |
| 语义缓存治理 | **FAIL** | 无租户隔离、TTL、版本、失效、污染清理 |
| 备份 | **FAIL** | 无 |
| 日志留存 | **FAIL** | 无策略 |

## 5. 缺失能力优先级

| 优先级 | 状态 | 建议先处理 |
|---|---|---|
| P0 | **FAIL** | `.env.example`、可移植启动、依赖锁定、测试依赖声明、默认弱口令、凭据注入规范 |
| P0 | **FAIL** | 修复 `cleanup.py` 与本机硬编码；建立可复现测试命令 |
| P1 | **FAIL** | API/SSE 集成测试、前端 E2E、结构化日志、基础指标、迁移体系 |
| P1 | **FAIL** | 文档上传大小/类型/隔离、知识域与 ACL 数据模型 |
| P1 | **PARTIAL** | 评测数据集与检索/答案质量门禁 |
| P2 | **FAIL** | Agentic RAG、Graph RAG、知识版本与块级血缘 |
| P2 | **FAIL** | 容器化、CI/CD、备份恢复、容量与成本治理 |

## 6. 结论

**PASS**：当前能力足以作为本地功能基线和专业级升级起点。

**FAIL**：距离可复现、可评测、可观测、可安全部署的专业级 RAG 系统仍有显著差距。

**BLOCKED**：真实模型质量和端到端 RAG 效果在凭据到位前不能验收。

以上差距不得通过 Mock 或历史文档直接判定为通过。
