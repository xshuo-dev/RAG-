# RAG Studio 实施路线图

- 文档状态：待下一阶段开发授权
- 编写日期：2026-11-27
- 基线 HEAD：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 设计依据：[RAG Studio 目标架构](../architecture/RAG_STUDIO_TARGET_ARCHITECTURE.md)
- 当前实施状态：**NOT VERIFIED**（本文件不包含已实施功能）

## 1. 路线图原则

| 原则 | 状态 | 说明 |
|---|---|---|
| 先稳基线再扩能力 | **PASS** | 先解决恢复、可复现、安全与测试问题 |
| 先评测再 Agent/Graph | **PASS** | 没有检索与答案基线，不引入复杂编排 |
| 先模块化单体再拆服务 | **PASS** | 降低一次性重写风险 |
| 数据模型优先 | **PASS** | 文档版本、块血缘、ACL 是后续能力前置条件 |
| 每阶段独立验收 | **PASS** | 未达门禁不得进入下一阶段 |
| 不破坏现有业务 | **PASS** | 每个迁移保留兼容窗口和回滚 |
| 真实链路验证 | **PASS** | 禁止用 Mock 通过模型/检索质量门禁 |
| 成本与安全可审计 | **PASS** | 每阶段记录依赖、数据、权限和外部调用变化 |

## 2. 阶段总览

| 阶段 | 目标 | 预计周期 | 状态 |
|---|---|---|---|
| P0 | 基线与恢复可复现 | 1-2 周 | **NOT VERIFIED** |
| P1 | 数据、权限与迁移基础 | 3-4 周 | **NOT VERIFIED** |
| P2 | 文档智能与知识生命周期 | 4-6 周 | **NOT VERIFIED** |
| P3 | 混合检索、重排与引用 | 3-5 周 | **NOT VERIFIED** |
| P4 | 评测与可观测闭环 | 3-4 周 | **NOT VERIFIED** |
| P5 | Agentic RAG | 4-6 周 | **NOT VERIFIED** |
| P6 | Graph RAG | 4-6 周 | **NOT VERIFIED** |
| P7 | 生产部署与运维就绪 | 3-5 周 | **NOT VERIFIED** |

说明：周期是单人/小团队的初始估算，不是交付承诺；实际以验收门禁和风险评审为准。

依赖关系：

```text
P0 -> P1 -> P2 -> P3 -> P4 -> P5
                 \-> P6
P1 -> P7
P4 -> P5/P6 发布门禁
```

## 3. P0：基线与恢复可复现

状态：**NOT VERIFIED**

### 3.1 交付物

| 交付物 | 状态 | 验收标准 |
|---|---|---|
| `.env.example` | **NOT VERIFIED** | 只含变量名和安全默认，不含真实 Key |
| 配置文档 | **NOT VERIFIED** | 覆盖 JWT、模型 URL、模型名、数据库路径、首次管理员 |
| 可移植启动脚本 | **NOT VERIFIED** | 不再写死 `C:\Users\...`；失败时有明确提示 |
| Python 依赖锁定 | **NOT VERIFIED** | 使用锁文件或完全固定版本；环境可重建 |
| 测试/压测依赖 | **NOT VERIFIED** | pytest/locust 等进入 dev requirements 或独立文件 |
| 修复压测清理脚本 | **NOT VERIFIED** | 从配置读取 DB；正确删除账号/会话/消息 |
| README 恢复指南 | **NOT VERIFIED** | 新机器照文档可完成安装、测试、启动 |
| 默认管理员安全策略 | **NOT VERIFIED** | 不再固定 `123456`，首次启动强制设置/改密 |
| 依赖安全门禁 | **NOT VERIFIED** | 修复或明确隔离 3 个 high 前端漏洞 |

### 3.2 验收命令

| 检查 | 状态 | 目标 |
|---|---|---|
| 干净环境安装 | **NOT VERIFIED** | 后端/前端可按文档安装 |
| 后端测试 | **NOT VERIFIED** | 在临时目录权限受限时仍可稳定运行 |
| 前端构建 | **NOT VERIFIED** | 退出码 0，无未解释告警 |
| 后端健康 | **NOT VERIFIED** | `/api/health` 200 |
| 前端代理 | **NOT VERIFIED** | `/api/health` 200 |
| 配置缺失失败信息 | **NOT VERIFIED** | 错误可读，不回显密钥 |

### 3.3 风险

| 风险 | 状态 | 缓解 |
|---|---|---|
| 依赖升级引入不兼容 | **NOT VERIFIED** | 先锁当前已验证版本，再单独升级 |
| 默认密码变更影响旧数据 | **NOT VERIFIED** | 首次启动迁移/改密流程，保留兼容窗口 |
| 修复脚本触碰真实 DB | **NOT VERIFIED** | 强制显式 `--db` 和 dry-run |

## 4. P1：数据、权限与迁移基础

状态：**NOT VERIFIED**

### 4.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| Workspace/KnowledgeBase 模型 | **NOT VERIFIED** | 所有数据带 workspace/kb 边界 |
| 文档/版本/块血缘模型 | **NOT VERIFIED** | 用户问题可追溯到版本、页、块 |
| ACL 模型 | **NOT VERIFIED** | 角色/标签/知识域组合授权 |
| Alembic 迁移 | **NOT VERIFIED** | 从现有表平滑前进，支持回滚 |
| Repository 边界 | **NOT VERIFIED** | API/业务不直接散落 ORM 查询 |
| 密钥注入策略 | **NOT VERIFIED** | 本地 `.env`、CI Secret、生产 Secret Manager |
| 审计日志模型 | **NOT VERIFIED** | 登录、上传、删除、权限、导出、配置变更 |
| 备份恢复脚本 | **NOT VERIFIED** | SQLite/对象/索引一致性备份演练 |

### 4.2 数据迁移策略

| 步骤 | 状态 | 要求 |
|---|---|---|
| 1. 结构快照 | **NOT VERIFIED** | 对现有 SQLite/Milvus 记录做只读盘点 |
| 2. 兼容层 | **NOT VERIFIED** | 新字段允许空值，旧 API 行为不变 |
| 3. 回填 | **NOT VERIFIED** | 为现有用户/文档分配默认 workspace/kb |
| 4. 双读/校验 | **NOT VERIFIED** | 计数、哈希、抽样一致 |
| 5. 切换 | **NOT VERIFIED** | 显式开关和回滚脚本 |
| 6. 旧路径保留 | **NOT VERIFIED** | 至少一个发布窗口可回退 |

### 4.3 验收门禁

- **NOT VERIFIED**：越权读取、写入、删除、检索用例全部拒绝。
- **NOT VERIFIED**：迁移前后文档/块/会话计数一致。
- **NOT VERIFIED**：回滚后旧版本仍可启动。
- **NOT VERIFIED**：备份恢复演练成功。

## 5. P2：Document Intelligence 与 Knowledge Processing

状态：**NOT VERIFIED**

### 5.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| Parser Interface | **NOT VERIFIED** | TXT/MD/PDF/DOCX/HTML 统一接口 |
| MIME/magic 校验 | **NOT VERIFIED** | 不信任扩展名 |
| 流式上传与配额 | **NOT VERIFIED** | 大小、页数、压缩率、超时 |
| 隔离存储 | **NOT VERIFIED** | 原文件不直接进入可执行路径 |
| OCR Adapter | **NOT VERIFIED** | 扫描件支持，记录置信度 |
| Layout/Table 结构 | **NOT VERIFIED** | 页码、标题路径、表格摘要 |
| 异步任务流水线 | **NOT VERIFIED** | queued/parsed/chunked/embedded/indexed/published |
| 原子发布 | **NOT VERIFIED** | 全量索引完成再切换版本 |
| 重试/死信 | **NOT VERIFIED** | 幂等、错误分类、可视化管理 |
| 文档更新/删除 | **NOT VERIFIED** | 版本链、软删除、补偿清理 |
| 知识质量规则 | **NOT VERIFIED** | 空块、重复、低信息密度、敏感内容 |

### 5.2 验收门禁

| 检查 | 状态 | 目标 |
|---|---|---|
| 解析回归集 | **NOT VERIFIED** | 每类格式固定样本，质量不低于阈值 |
| 失败恢复 | **NOT VERIFIED** | 外部 Embedding 超时/429 可重试 |
| 原子性 | **NOT VERIFIED** | 失败版本不进入可检索集合 |
| 删除一致性 | **NOT VERIFIED** | 原文、向量、图谱、缓存均清理或标记 |
| 版本回滚 | **NOT VERIFIED** | 任意已发布版本可回退 |

## 6. P3：Hybrid Retrieval、Rerank 与引用

状态：**NOT VERIFIED**

### 6.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| Retrieval Provider 接口 | **NOT VERIFIED** | Dense/Sparse/Graph 可组合 |
| ACL/元数据过滤 | **NOT VERIFIED** | 权限下推到向量查询和 SQL |
| Query Understanding | **NOT VERIFIED** | 归一化、意图、改写、分解 |
| 融合策略 | **NOT VERIFIED** | 可配置 RRF/权重，记录候选 |
| Diversity | **NOT VERIFIED** | MMR/聚类去重 |
| Rerank Gateway | **NOT VERIFIED** | 主/备模型、分批、超时、熔断 |
| Context Builder | **NOT VERIFIED** | token 预算与稳定引用编号 |
| Citation Guard | **NOT VERIFIED** | 引用存在性与支持性校验 |
| 降级策略 | **NOT VERIFIED** | 单路检索/重排失败仍可返回可信结果 |
| 缓存治理 | **NOT VERIFIED** | workspace/权限/索引版本/TTL 隔离 |

### 6.2 验收门禁

| 指标 | 状态 | 目标 |
|---|---|---|
| Recall@K | **NOT VERIFIED** | 相比当前基线提升并达到业务阈值 |
| NDCG@K | **NOT VERIFIED** | 重排后提升，不能用历史报告代替 |
| 引用准确率 | **NOT VERIFIED** | 关键陈述有可验证证据 |
| 越权检索 | **NOT VERIFIED** | 0 个跨 workspace/ACL 泄漏 |
| P95 检索延迟 | **NOT VERIFIED** | 达到设定 SLO |
| 外部服务失败 | **NOT VERIFIED** | 有可观测降级，不出现无提示 500 |

## 7. P4：RAG Evaluation 与 Observability

状态：**NOT VERIFIED**

### 7.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| 评测数据集仓库 | **NOT VERIFIED** | 问题/证据/答案/标注/版本 |
| 检索指标 | **NOT VERIFIED** | Recall/Precision/MRR/NDCG |
| 答案指标 | **NOT VERIFIED** | Faithfulness、相关性、完整性 |
| 引用指标 | **NOT VERIFIED** | 引用精确率/召回率/支持度 |
| 回归门禁 | **NOT VERIFIED** | CI 比较基线，超阈值阻断 |
| 结构化日志 | **NOT VERIFIED** | request_id/trace_id/workspace/stage |
| 指标 | **NOT VERIFIED** | API、检索、重排、LLM、任务、成本 |
| 分布式追踪 | **NOT VERIFIED** | 阶段 span 与外部依赖 |
| 告警 | **NOT VERIFIED** | 5xx、超时、解析失败、引用缺失、成本异常 |
| Dashboard | **NOT VERIFIED** | 运维 + 质量 + 成本 |

### 7.2 验收门禁

- **NOT VERIFIED**：固定评测集可一键运行。
- **NOT VERIFIED**：每个回答能从 trace 回放检索/重排/模型输入摘要。
- **NOT VERIFIED**：模型、索引或 Prompt 变更必须产生对比报告。
- **NOT VERIFIED**：P0 故障可在 5 分钟内定位到阶段。
- **NOT VERIFIED**：成本按 workspace/模型/功能可拆分。

## 8. P5：Agentic RAG

状态：**NOT VERIFIED**

前置：P1 权限、P3 检索、P4 评测均已通过。

### 8.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| Router | **NOT VERIFIED** | 直接回答/检索/图/工具/澄清 |
| Planner | **NOT VERIFIED** | 有限步数计划与停止条件 |
| Sufficiency Judge | **NOT VERIFIED** | 证据充分性判断 |
| Tool Registry | **NOT VERIFIED** | 白名单、输入 schema、权限、预算 |
| Tool Sandbox | **NOT VERIFIED** | 网络/文件/数据库访问隔离 |
| Memory | **NOT VERIFIED** | 会话/任务/纠偏，带 TTL 和隔离 |
| Clarification | **NOT VERIFIED** | 主动追问缺失条件 |
| Citation Validation | **NOT VERIFIED** | 输出引用与证据一致 |
| Human Handoff | **NOT VERIFIED** | 高风险/失败转人工 |
| Agent Trace | **NOT VERIFIED** | 计划、工具、证据、停止原因全记录 |

### 8.2 验收门禁

| 指标 | 状态 | 目标 |
|---|---|---|
| 任务成功率 | **NOT VERIFIED** | 相比固定流水线有可证明提升 |
| 工具调用正确率 | **NOT VERIFIED** | 参数、权限、幂等符合 schema |
| 越权工具调用 | **NOT VERIFIED** | 0 |
| 无限循环 | **NOT VERIFIED** | 0；必须命中步数/时间/token 上限 |
| 引用准确率 | **NOT VERIFIED** | 不低于固定流水线 |
| 成本增量 | **NOT VERIFIED** | 在预算内并有降级策略 |
| 人工接管 | **NOT VERIFIED** | 可触发、可审计、可恢复 |

## 9. P6：Graph RAG

状态：**NOT VERIFIED**

前置：P2 块级血缘、P3 混合检索、P4 评测。

### 9.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| 图 schema | **NOT VERIFIED** | 实体/关系类型、约束、版本 |
| 实体抽取 | **NOT VERIFIED** | 领域 schema 约束、置信度 |
| 关系抽取 | **NOT VERIFIED** | 每关系绑定证据块 |
| 实体消歧 | **NOT VERIFIED** | 别名、同义词、合并策略 |
| 图谱存储 | **NOT VERIFIED** | 图数据库或 PostgreSQL 图模型 |
| 图检索工具 | **NOT VERIFIED** | k-hop、路径、实体过滤 |
| 图/向量融合 | **NOT VERIFIED** | 可解释权重和候选合并 |
| 社区摘要 | **NOT VERIFIED** | 主题聚合，保留证据 |
| 图谱评测 | **NOT VERIFIED** | 实体/关系准确率与引用支持度 |

### 9.2 验收门禁

- **NOT VERIFIED**：实体/关系抽取有标注集和人工抽检。
- **NOT VERIFIED**：每个图结论能回到原文证据。
- **NOT VERIFIED**：Graph RAG 相比 Hybrid RAG 在目标问题上显著提升。
- **NOT VERIFIED**：图谱更新/回滚不破坏向量检索。
- **NOT VERIFIED**：ACL 在图遍历中强制生效。

## 10. P7：生产部署与运维就绪

状态：**NOT VERIFIED**

可与 P3/P4 并行，但上线门禁在全部适用阶段通过后执行。

### 10.1 交付物

| 交付物 | 状态 | 说明 |
|---|---|---|
| Dockerfile | **NOT VERIFIED** | 可复现、非 root、最小镜像 |
| Compose/K8s | **NOT VERIFIED** | 本地/预发/生产 |
| 反向代理 | **NOT VERIFIED** | TLS、超时、SSE 缓冲关闭、限流 |
| CI/CD | **NOT VERIFIED** | 测试、构建、SCA、镜像扫描、发布 |
| 迁移流水线 | **NOT VERIFIED** | 前进/回滚/备份 |
| 健康/就绪探针 | **NOT VERIFIED** | 检查依赖和队列 |
| 备份恢复 | **NOT VERIFIED** | RPO/RTO 演练 |
| 灰度 | **NOT VERIFIED** | 索引/模型/应用版本灰度 |
| 容量测试 | **NOT VERIFIED** | 文档量、QPS、token、成本 |
| Runbook | **NOT VERIFIED** | 故障、回滚、恢复、审计 |

### 10.2 上线门禁

| 门禁 | 状态 | 标准 |
|---|---|---|
| 安全评审 | **NOT VERIFIED** | 越权、注入、上传、密钥、依赖全部通过 |
| 质量评审 | **NOT VERIFIED** | 评测集和人工抽检达标 |
| 性能评审 | **NOT VERIFIED** | SLO 与容量满足 |
| 灾备评审 | **NOT VERIFIED** | 恢复演练成功 |
| 运维评审 | **NOT VERIFIED** | 告警、Runbook、值班、回滚明确 |
| 数据合规 | **NOT VERIFIED** | 留存、删除、导出、审计符合要求 |

## 11. 关键路径与并行建议

| 工作流 | 状态 | 建议 |
|---|---|---|
| 安全/配置整改 | **NOT VERIFIED** | P0 立即执行，阻塞所有发布 |
| 数据模型/迁移 | **NOT VERIFIED** | P1 主关键路径 |
| 文档智能 | **NOT VERIFIED** | P2，可与权限模型部分并行 |
| 检索/重排 | **NOT VERIFIED** | P3，依赖 P1/P2 元数据与血缘 |
| 评测/可观测 | **NOT VERIFIED** | P4，应在 P2/P3 期间持续建设 |
| Agent | **NOT VERIFIED** | P5，严格依赖 P3/P4 |
| Graph | **NOT VERIFIED** | P6，可与 P5 并行但共用同一证据模型 |
| 部署 | **NOT VERIFIED** | P7 并行准备，最终统一上线 |

## 12. 风险登记

| 风险 | 状态 | 影响 | 缓解 |
|---|---|---|---|
| 现有数据模型不支持多租户 | **FAIL** | 迁移返工 | P1 先定边界，再扩功能 |
| 外部模型配额/限流 | **BLOCKED** | 真实评测不可用 | 凭据到位、配额申请、降级与缓存 |
| Embedding 模型变更导致索引失效 | **NOT VERIFIED** | 检索质量突变 | embedding_profile + 重建/双索引 |
| SQLite 并发与迁移限制 | **NOT VERIFIED** | 生产不稳定 | 目标 PostgreSQL，分阶段迁移 |
| 历史压测数字不可复现 | **NOT VERIFIED** | 容量误判 | 新环境、新脚本、新报告 |
| 前端依赖高危 | **FAIL** | 构建/开发供应链风险 | 升级并复测，SCA 门禁 |
| Agent 成本失控 | **NOT VERIFIED** | 费用和延迟上升 | 预算、步数上限、路由、缓存 |
| Graph 质量差 | **NOT VERIFIED** | 错误关联放大 | schema 约束、证据链、评测门禁 |
| Prompt Injection | **FAIL** | 数据泄漏/越权工具 | 内容隔离、工具权限、输出策略 |
| 默认弱口令 | **FAIL** | 初始接管风险 | 首次强制改密/一次性初始化 |

## 13. 阶段门禁模板

每个阶段结束时必须提交：

| 材料 | 状态 | 要求 |
|---|---|---|
| 变更说明 | **NOT VERIFIED** | 范围、未做事项、兼容性 |
| 测试证据 | **NOT VERIFIED** | 真实命令与输出，不以 Mock 代替外部能力 |
| 数据迁移证据 | **NOT VERIFIED** | 前后计数、抽样、回滚 |
| 安全证据 | **NOT VERIFIED** | 权限、密钥、依赖、攻击用例 |
| 性能证据 | **NOT VERIFIED** | 基线对比、P95/P99、成本 |
| 评测报告 | **NOT VERIFIED** | 检索/答案/引用指标 |
| 回滚方案 | **NOT VERIFIED** | 已验证可执行 |

## 14. 下一阶段启动条件

| 条件 | 状态 | 说明 |
|---|---|---|
| 用户明确授权 | **BLOCKED** | 本阶段完成后必须等待授权 |
| 外部模型凭据可用 | **BLOCKED** | 用于真实 RAG 评测，不写入仓库 |
| 评测预算批准 | **BLOCKED** | 真实调用可能产生费用 |
| P0 范围确认 | **NOT VERIFIED** | 建议先只做基线与安全整改 |
| 数据备份确认 | **NOT VERIFIED** | 后续改动前建立可恢复快照 |

## 15. 建议的下一阶段第一批任务

| 顺序 | 任务 | 状态 |
|---|---|---|
| 1 | 生成 `.env.example` 与配置文档 | **NOT VERIFIED** |
| 2 | 生成随机 JWT Secret 的本地初始化流程，不提交密钥 | **NOT VERIFIED** |
| 3 | 修复 `start.bat` 和 `cleanup.py` 的可移植性 | **NOT VERIFIED** |
| 4 | 锁定 Python 依赖并声明测试/压测依赖 | **NOT VERIFIED** |
| 5 | 修复/验证前端 3 个 high 依赖漏洞 | **NOT VERIFIED** |
| 6 | 加入 API TestClient 与 SSE 契约测试 | **NOT VERIFIED** |
| 7 | 建立真实凭据注入与 `/api/chat` 真实冒烟流程 | **NOT VERIFIED** |
| 8 | 建立最小评测集与检索/答案基线 | **NOT VERIFIED** |
| 9 | 设计 Workspace/KnowledgeBase/ACL 迁移 | **NOT VERIFIED** |
| 10 | 建立结构化日志和请求 trace | **NOT VERIFIED** |

## 16. 路线图结论

**PASS**：路线图覆盖恢复、数据、文档智能、检索、重排、Agent、Graph、评测、可观测、安全与部署。

**FAIL**：当前没有阶段进入实施，不能声称任何目标能力已完成。

**BLOCKED**：真实模型验证与下一阶段开发均等待凭据和明确授权。

**NOT VERIFIED**：所有周期、指标和容量目标均为待验证计划，不得作为交付承诺。
