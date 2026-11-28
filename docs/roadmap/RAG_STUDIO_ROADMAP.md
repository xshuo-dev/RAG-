# RAG Studio V2 路线图

- 文档版本：V2-DRAFT-1
- 状态：规划完成，未批准实施
- 编写日期：2026-11-27
- 基线：本地 `d12357a`，远端 `main` `cf951c3`
- 当前门禁：P0 代码实施等待批准；P1-P10 一律禁止提前开发

> 阶段编号口径说明：本文件初稿中的 P5（Rerank/引用）、P9（Graph RAG）为**早期规划编号**。
> 自《RAG Studio V2 — 全阶段连续开发总授权书》起，权威阶段编号为：**P5 = Graph RAG**。
> 实施状态以 `docs/roadmap/IMPLEMENTATION_STATUS.md` 的权威编号为准。

## 1. 路线图结论

| 项目 | 状态 | 说明 |
|---|---|---|
| P0-P10 划分 | **PASS** | 阶段目标、交付、依赖和退出条件已定义 |
| P0 实施方案 | **PASS** | 详见 [P0_IMPLEMENTATION_PLAN.md](P0_IMPLEMENTATION_PLAN.md)，仅设计 |
| 依赖关系图 | **PASS** | 详见 [PHASE_DEPENDENCY_MAP.md](PHASE_DEPENDENCY_MAP.md) |
| 现状差距矩阵 | **PASS** | 详见 [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) |
| 工程治理 | **PASS** | 详见 [ENGINEERING_GOVERNANCE.md](ENGINEERING_GOVERNANCE.md) |
| 任何阶段代码实施 | **NOT VERIFIED** | 未开始 |
| 真实模型质量 | **BLOCKED** | 无凭据/预算 |

## 2. 阶段总览

| 阶段 | 目标 | 预计周期 | 前置 | 状态 |
|---|---|---|---|---|
| P0 | 基线与恢复可复现、安全默认、测试入口 | 1-2 周 | 批准 | **NOT VERIFIED** |
| P1 | 数据、租户、权限、迁移、备份基础 | 3-4 周 | P0 | **NOT VERIFIED** |
| P2 | Document Intelligence | 4-6 周 | P0/P1 | **NOT VERIFIED** |
| P3 | Knowledge Processing 与索引生命周期 | 3-5 周 | P1/P2 | **NOT VERIFIED** |
| P4 | Hybrid Retrieval | 3-5 周 | P1/P3 | **NOT VERIFIED** |
| P5 | Rerank、上下文与引用 | 2-4 周 | P4 | **NOT VERIFIED** |
| P6 | RAG Evaluation 与回归门禁 | 3-4 周 | P0/P3/P4/P5 | **NOT VERIFIED** |
| P7 | Observability 与审计 | 3-4 周 | P0/P1 | **NOT VERIFIED** |
| P8 | Agentic RAG | 4-6 周 | P1/P4/P5/P6/P7 | **NOT VERIFIED** |
| P9 | Graph RAG | 4-6 周 | P2/P3/P4/P6 | **NOT VERIFIED** |
| P10 | 部署与生产就绪 | 3-5 周 | P0/P1/P6/P7 | **NOT VERIFIED** |

周期是小团队初始估算，不是承诺。实际以验收和风险评审为准。

## 3. P0：基线与恢复可复现

### 3.1 阶段目标

在不引入新业务能力的前提下，使项目具备：

- 可复现安装。
- 安全配置注入。
- 可移植启动。
- 可执行测试。
- 可安全清理的压测数据。
- 明确证据分级。
- 可回滚基线改动。

### 3.2 交付物

| 交付物 | 状态 |
|---|---|
| `.env.example` 与配置说明 | **NOT VERIFIED** |
| 可移植启动/停止脚本 | **NOT VERIFIED** |
| Python 依赖锁定 | **NOT VERIFIED** |
| dev/test/load requirements | **NOT VERIFIED** |
| 默认管理员安全初始化 | **NOT VERIFIED** |
| 测试临时目录与命令标准化 | **NOT VERIFIED** |
| API/SSE 契约测试骨架 | **NOT VERIFIED** |
| 压测清理脚本修复 | **NOT VERIFIED** |
| 依赖安全基线 | **NOT VERIFIED** |

### 3.3 退出条件

| 条件 | 状态 |
|---|---|
| 干净环境按文档安装 | **NOT VERIFIED** |
| 后端测试稳定通过 | **NOT VERIFIED** |
| 前端构建稳定通过 | **NOT VERIFIED** |
| 后端/前端健康检查通过 | **NOT VERIFIED** |
| 配置缺失时错误可读 | **NOT VERIFIED** |
| 无默认弱口令 | **NOT VERIFIED** |
| 真实模型冒烟有明确证据或 BLOCKED | **BLOCKED** |
| 回滚演练完成 | **NOT VERIFIED** |

详细设计：`P0_IMPLEMENTATION_PLAN.md`。

## 4. P1：数据、租户、权限与迁移基础

### 4.1 目标

建立后续所有能力依赖的数据边界和权限边界。

### 4.2 交付物

| 交付物 | 状态 |
|---|---|
| Workspace/KnowledgeBase 模型 | **NOT VERIFIED** |
| Document/Version/Chunk 血缘 | **NOT VERIFIED** |
| ACL/RBAC/ABAC 基础 | **NOT VERIFIED** |
| Repository 边界 | **NOT VERIFIED** |
| Alembic 迁移 | **NOT VERIFIED** |
| 审计事件模型 | **NOT VERIFIED** |
| 备份恢复脚本 | **NOT VERIFIED** |
| 旧数据兼容与回填 | **NOT VERIFIED** |

### 4.3 退出条件

- **NOT VERIFIED**：迁移前进/回滚均成功。
- **NOT VERIFIED**：权限负向测试无越权。
- **NOT VERIFIED**：备份恢复演练达到批准 RPO/RTO。
- **NOT VERIFIED**：现有 API 在兼容窗口内保持可用。

## 5. P2：Document Intelligence

### 5.1 目标

把“按扩展名读文本”升级为可追溯、可恢复、可评估的文档智能流水线。

### 5.2 交付物

| 交付物 | 状态 |
|---|---|
| Upload Gateway 与安全校验 | **NOT VERIFIED** |
| Parser Interface/Router | **NOT VERIFIED** |
| PDF 版面/页码/表格 | **NOT VERIFIED** |
| DOCX 结构 | **NOT VERIFIED** |
| HTML | **NOT VERIFIED** |
| OCR Adapter | **NOT VERIFIED** |
| 规范化与质量规则 | **NOT VERIFIED** |
| 异步解析任务 | **NOT VERIFIED** |
| 解析评测集 | **NOT VERIFIED** |

### 5.3 退出条件

- **NOT VERIFIED**：承诺格式均有真实样本回归。
- **NOT VERIFIED**：失败解析不进入发布集合。
- **NOT VERIFIED**：解析质量达到批准阈值。
- **NOT VERIFIED**：上传安全用例全拒绝。

## 6. P3：Knowledge Processing 与索引生命周期

### 6.1 目标

让知识入库具备版本、原子发布、幂等、补偿和可重建能力。

### 6.2 交付物

| 交付物 | 状态 |
|---|---|
| 稳定 chunk 与元数据 | **NOT VERIFIED** |
| Embedding profile | **NOT VERIFIED** |
| Index manifest | **NOT VERIFIED** |
| 原子发布/回滚 | **NOT VERIFIED** |
| 删除/更新补偿 | **NOT VERIFIED** |
| 索引重建 | **NOT VERIFIED** |
| 死信与人工重入 | **NOT VERIFIED** |
| 知识质量门禁 | **NOT VERIFIED** |

### 6.3 退出条件

- **NOT VERIFIED**：重复任务不重复产生资产。
- **NOT VERIFIED**：失败版本不可检索。
- **NOT VERIFIED**：已发布版本可回滚。
- **NOT VERIFIED**：删除所有资产一致。
- **NOT VERIFIED**：索引可离线重建并校验。

## 7. P4：Hybrid Retrieval

### 7.1 目标

建立权限安全、可配置、可解释、可降级的多路检索。

### 7.2 交付物

| 交付物 | 状态 |
|---|---|
| 检索请求/候选契约 | **NOT VERIFIED** |
| Dense/Sparse Provider | **NOT VERIFIED** |
| ACL/元数据过滤 | **NOT VERIFIED** |
| Query Understanding | **NOT VERIFIED** |
| RRF/加权融合 | **NOT VERIFIED** |
| 去重与多样性 | **NOT VERIFIED** |
| 超时与降级 | **NOT VERIFIED** |
| 缓存隔离 | **NOT VERIFIED** |

### 7.3 退出条件

- **NOT VERIFIED**：Recall/NDCG 相对基线达标。
- **NOT VERIFIED**：权限负向测试无泄漏。
- **NOT VERIFIED**：单路失败可显式降级。
- **NOT VERIFIED**：每次检索可解释、可追踪。

## 8. P5：Rerank、上下文与引用

### 8.1 目标

把粗排结果转化为可验证的上下文和引用证据。

### 8.2 交付物

| 交付物 | 状态 |
|---|---|
| Rerank Gateway | **NOT VERIFIED** |
| 批处理/超时/熔断 | **NOT VERIFIED** |
| 主备与降级 | **NOT VERIFIED** |
| Context Builder | **NOT VERIFIED** |
| Citation Validator | **NOT VERIFIED** |
| 引用展示接口 | **NOT VERIFIED** |
| 重排/引用评测 | **NOT VERIFIED** |

### 8.3 退出条件

- **NOT VERIFIED**：引用可定位到版本/页/块。
- **NOT VERIFIED**：无证据陈述率低于批准阈值。
- **NOT VERIFIED**：重排质量提升有真实评测证据。
- **NOT VERIFIED**：外部失败不静默。

## 9. P6：RAG Evaluation

### 9.1 目标

建立不依赖人工记忆的可重复质量门禁。

### 9.2 交付物

| 交付物 | 状态 |
|---|---|
| 数据集版本化 | **NOT VERIFIED** |
| 检索/重排指标 | **NOT VERIFIED** |
| 答案/引用指标 | **NOT VERIFIED** |
| Agent/安全指标 | **NOT VERIFIED** |
| Judge 校准 | **NOT VERIFIED** |
| 回归报告 | **NOT VERIFIED** |
| CI 门禁 | **NOT VERIFIED** |
| 成本/性能评测 | **NOT VERIFIED** |

### 9.3 退出条件

- **NOT VERIFIED**：固定快照可重复运行。
- **NOT VERIFIED**：真实模型评测有 `EV-R` 证据。
- **NOT VERIFIED**：指标下降阻止发布。
- **NOT VERIFIED**：人工抽检与 Judge 校准完成。
- **BLOCKED**：无凭据/预算时，真实质量门禁不可通过。

## 10. P7：Observability 与审计

### 10.1 目标

让每次请求、解析、检索、重排、生成和工具调用可见、可排障、可审计。

### 10.2 交付物

| 交付物 | 状态 |
|---|---|
| 结构化日志 | **NOT VERIFIED** |
| Metrics | **NOT VERIFIED** |
| Distributed Tracing | **NOT VERIFIED** |
| RAG 质量指标 | **NOT VERIFIED** |
| 审计日志 | **NOT VERIFIED** |
| Dashboard | **NOT VERIFIED** |
| 告警/Runbook | **NOT VERIFIED** |

### 10.3 退出条件

- **NOT VERIFIED**：全链路 trace 可回放。
- **NOT VERIFIED**：P0 故障可定位到阶段。
- **NOT VERIFIED**：审计字段完整且不可由业务用户改写。
- **NOT VERIFIED**：告警可触发、可恢复。

## 11. P8：Agentic RAG

### 11.1 目标

在已评测的检索和引用能力上，增加受控规划、路由、工具、记忆和人工接管。

### 11.2 交付物

| 交付物 | 状态 |
|---|---|
| Router | **NOT VERIFIED** |
| Planner | **NOT VERIFIED** |
| Sufficiency Judge | **NOT VERIFIED** |
| Tool Registry/Sandbox | **NOT VERIFIED** |
| Memory | **NOT VERIFIED** |
| Citation Validation | **NOT VERIFIED** |
| Human Handoff | **NOT VERIFIED** |
| Agent Trace/Eval | **NOT VERIFIED** |

### 11.3 退出条件

- **NOT VERIFIED**：无无限循环和无界成本。
- **NOT VERIFIED**：工具越权为 0。
- **NOT VERIFIED**：相较固定 Pipeline 有真实质量提升。
- **NOT VERIFIED**：可一键回退固定 RAG。

## 12. P9：Graph RAG

### 12.1 目标

在证据模型之上增加实体/关系、图检索和多跳证据融合。

### 12.2 交付物

| 交付物 | 状态 |
|---|---|
| 图 schema | **NOT VERIFIED** |
| 实体/关系抽取 | **NOT VERIFIED** |
| 实体消歧 | **NOT VERIFIED** |
| 图存储 | **NOT VERIFIED** |
| 图检索工具 | **NOT VERIFIED** |
| 图谱与向量融合 | **NOT VERIFIED** |
| 社区/主题摘要 | **NOT VERIFIED** |
| 图谱评测 | **NOT VERIFIED** |

### 12.3 退出条件

- **NOT VERIFIED**：每条关系有原文证据。
- **NOT VERIFIED**：跨租户图遍历为 0。
- **NOT VERIFIED**：在目标问题上较 Hybrid RAG 有真实增益。
- **NOT VERIFIED**：图谱重建/回滚可用。

## 13. P10：部署与生产就绪

### 13.1 目标

把经过评测的系统部署为可恢复、可扩展、可运维的服务。

### 13.2 交付物

| 交付物 | 状态 |
|---|---|
| Dockerfile | **NOT VERIFIED** |
| Compose/K8s | **NOT VERIFIED** |
| 反向代理/TLS/SSE | **NOT VERIFIED** |
| CI/CD | **NOT VERIFIED** |
| 迁移流水线 | **NOT VERIFIED** |
| 健康/就绪探针 | **NOT VERIFIED** |
| 备份/灾备 | **NOT VERIFIED** |
| 灰度/回滚 | **NOT VERIFIED** |
| 容量/成本测试 | **NOT VERIFIED** |
| Runbook | **NOT VERIFIED** |

### 13.3 退出条件

- **NOT VERIFIED**：安全、质量、性能、灾备、运维五类评审通过。
- **NOT VERIFIED**：RPO/RTO 演练成功。
- **NOT VERIFIED**：生产配置与密钥隔离验证通过。
- **NOT VERIFIED**：回滚演练成功。
- **BLOCKED**：真实模型容量与成本未验证时不得上线。

## 14. 横切工作流

| 工作流 | 覆盖阶段 | 状态 |
|---|---|---|
| 测试与证据 | P0-P10 | **NOT VERIFIED** |
| 安全与隐私 | P0-P10 | **NOT VERIFIED** |
| 可观测性 | P0-P10 | **NOT VERIFIED** |
| 评测与回归 | P2-P10 | **NOT VERIFIED** |
| 文档与变更记录 | P0-P10 | **NOT VERIFIED** |
| 数据迁移与回滚 | P1-P10 | **NOT VERIFIED** |
| 成本治理 | P3-P10 | **NOT VERIFIED** |

## 15. 阶段执行协议

每个阶段实施前必须提交并获批准：

| 项目 | 状态 |
|---|---|
| 阶段目标 | **NOT VERIFIED** |
| 现状分析 | **NOT VERIFIED** |
| 架构设计 | **NOT VERIFIED** |
| 实施任务 | **NOT VERIFIED** |
| 文件变更清单 | **NOT VERIFIED** |
| 测试计划 | **NOT VERIFIED** |
| 验收条件 | **NOT VERIFIED** |
| 风险与回滚 | **NOT VERIFIED** |

每个阶段结束后必须提交阶段总结报告：

| 项目 | 状态 |
|---|---|
| 实际变更 | **NOT VERIFIED** |
| 测试证据 | **NOT VERIFIED** |
| 真实/模拟/Mock 区分 | **NOT VERIFIED** |
| 未完成项 | **NOT VERIFIED** |
| 风险变化 | **NOT VERIFIED** |
| 是否满足退出条件 | **NOT VERIFIED** |

## 16. 当前停止点

| 项目 | 状态 |
|---|---|
| 总体规划文档 | **PASS** |
| P0 实施方案 | **PASS** |
| 依赖图 | **PASS** |
| 现状差距矩阵 | **PASS** |
| 风险清单 | **PASS** |
| 验收标准 | **PASS** |
| P0 代码实施 | **BLOCKED** |
| P1-P10 开发 | **BLOCKED** |

**STOP：等待项目负责人批准 P0 实施。**
