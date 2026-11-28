# RAG Studio V2 阶段依赖图

- 文档版本：V2-DRAFT-1
- 状态：规划完成，未批准实施
- 日期：2026-11-27
- 适用范围：P0-P10

> 阶段编号口径说明：本文件初稿中的 P5（Rerank/引用）、P9（Graph RAG）为**早期规划编号**。
> 自《RAG Studio V2 — 全阶段连续开发总授权书》起，权威阶段编号为：**P5 = Graph RAG**。
> 下文表格保留原始规划编号，实施状态以 `docs/roadmap/IMPLEMENTATION_STATUS.md` 的权威编号为准。

## 1. 依赖图

```mermaid
flowchart TB
    P0[P0 基线治理]
    P1[P1 数据/租户/权限/迁移]
    P2[P2 Document Intelligence]
    P3[P3 Knowledge Processing/Index Lifecycle]
    P4[P4 Hybrid Retrieval]
    P5[P5 Rerank/Citation]
    P6[P6 RAG Evaluation]
    P7[P7 Observability/Audit]
    P8[P8 Agentic RAG]
    P9[P9 Graph RAG]
    P10[P10 Deployment/Production]

    P0 --> P1
    P0 --> P7
    P1 --> P2
    P1 --> P7
    P2 --> P3
    P1 --> P3
    P3 --> P4
    P1 --> P4
    P4 --> P5
    P3 --> P6
    P4 --> P6
    P5 --> P6
    P0 --> P6
    P6 --> P8
    P1 --> P8
    P4 --> P8
    P5 --> P8
    P7 --> P8
    P2 --> P9
    P3 --> P9
    P4 --> P9
    P6 --> P9
    P0 --> P10
    P1 --> P10
    P6 --> P10
    P7 --> P10

    P5 -. 质量门禁 .-> P10
    P8 -. 可选能力门禁 .-> P10
    P9 -. 可选能力门禁 .-> P10
```

图例：

- 实线：硬依赖，未满足不得进入下一阶段。
- 虚线：生产上线质量门禁，不是功能开发前置。
- P8/P9 可以选择性上线，但未验证不得对外宣称能力。

## 2. 依赖矩阵

| 阶段 | 硬依赖 | 软依赖 | 被谁依赖 | 状态 |
|---|---|---|---|---|
| P0 | 项目批准 | 无 | P1、P6、P7、P10 | **NOT VERIFIED** |
| P1 | P0 | P7 早期埋点 | P2、P3、P4、P7、P8、P10 | **NOT VERIFIED** |
| P2 | P0、P1 | P7 解析指标 | P3、P9 | **NOT VERIFIED** |
| P3 | P1、P2 | P6 解析/切分评测 | P4、P6、P9 | **NOT VERIFIED** |
| P4 | P1、P3 | P6 检索评测、P7 trace | P5、P6、P8、P9 | **NOT VERIFIED** |
| P5 | P4 | P6 重排/引用评测、P7 | P6、P8、P10 | **NOT VERIFIED** |
| P6 | P0、P3、P4、P5 | P1 数据隔离、P7 | P8、P9、P10 | **NOT VERIFIED** |
| P7 | P0、P1 | P6 质量指标 | P8、P10 | **NOT VERIFIED** |
| P8 | P1、P4、P5、P6、P7 | P9 图谱工具 | P10（可选） | **NOT VERIFIED** |
| P9 | P2、P3、P4、P6 | P8 图工具调用 | P10（可选） | **NOT VERIFIED** |
| P10 | P0、P1、P6、P7 | P5、P8、P9、P10 容量 | 无 | **NOT VERIFIED** |

## 3. 硬依赖说明

| 依赖 | 原因 | 状态 |
|---|---|---|
| P0 → P1 | 没有安全配置、可复现依赖和测试入口，不能安全改数据模型 | **NOT VERIFIED** |
| P1 → P2/P3 | 文档版本、租户、ACL、迁移是解析和入库前置 | **NOT VERIFIED** |
| P2 → P3 | 没有结构化解析，无法产生稳定块与血缘 | **NOT VERIFIED** |
| P3 → P4 | 检索依赖版本化索引、ACL 和块血缘 | **NOT VERIFIED** |
| P4 → P5 | 重排需要可解释候选集合 | **NOT VERIFIED** |
| P4/P5 → P6 | 没有检索/重排/引用能力，无法建立答案质量门禁 | **NOT VERIFIED** |
| P1/P7 → 生产 | 没有权限、审计和观测不能上线 | **NOT VERIFIED** |
| P6 → P8 | 没有质量基线，不能证明 Agent 改进或回归 | **NOT VERIFIED** |
| P2/P3/P4 → P9 | 图谱需要结构化块、版本和检索融合 | **NOT VERIFIED** |

## 4. 关键路径

```text
批准
  -> P0 基线
  -> P1 数据/权限/迁移
  -> P2 文档智能
  -> P3 知识处理
  -> P4 混合检索
  -> P5 重排/引用
  -> P6 评测
  -> P8 Agentic
  -> P10 生产
```

| 路径 | 状态 | 风险 |
|---|---|---|
| P0→P1→P2→P3→P4→P5→P6→P8→P10 | **NOT VERIFIED** | 最长关键路径 |
| P4→P9→P10 | **NOT VERIFIED** | 图能力可并行但依赖证据模型 |
| P1→P7→P10 | **NOT VERIFIED** | 治理与可观测可并行 |

P9 是否进入生产范围由项目负责人批准；未批准时不得阻塞 Hybrid RAG 的可用交付。

## 5. 可并行工作

| 并行组 | 阶段 | 条件 | 状态 |
|---|---|---|---|
| A | P1 数据模型 + P7 日志/trace 骨架 | P0 完成 | **NOT VERIFIED** |
| B | P2 解析器 + P6 评测数据规范 | P1 完成 | **NOT VERIFIED** |
| C | P3 索引版本 + P7 指标 | P2 基本可用 | **NOT VERIFIED** |
| D | P4 检索 + P6 检索评测 | P3 基本可用 | **NOT VERIFIED** |
| E | P5 重排 + P7 成本指标 | P4 可用 | **NOT VERIFIED** |
| F | P8 Agent + P9 Graph | P6/P7 通过 | **NOT VERIFIED** |
| G | P10 容器/CI/CD | 不改变业务契约 | **NOT VERIFIED** |

并行不得绕过阶段门禁。若共享文件/数据模型变化，必须先冻结 schema 或建立兼容层。

## 6. 数据依赖

```mermaid
flowchart LR
    WS[Workspace/KB] --> DOC[Document/Version]
    DOC --> CHUNK[Chunk + ACL]
    CHUNK --> IDX[Index Manifest]
    CHUNK --> GRAPH[Graph Entities/Relations]
    IDX --> RET[Retrieval]
    GRAPH --> RET
    RET --> CITE[Citation Evidence]
    CITE --> EVAL[Evaluation]
    RET --> EVAL
    EVAL --> GATE[Release Gate]
```

| 数据依赖 | 若缺失的后果 | 状态 |
|---|---|---|
| Workspace/KB | 无法做租户/知识域隔离 | **FAIL** |
| DocumentVersion | 无法回滚/重建/引用版本 | **FAIL** |
| Chunk ACL | 无法安全检索 | **FAIL** |
| Index Manifest | 无法原子发布/回滚 | **FAIL** |
| Citation Evidence | 无法评测引用和幻觉 | **FAIL** |
| Eval Dataset | 无法做质量门禁 | **FAIL** |

## 7. 阶段门禁依赖

| 门禁 | 依赖证据 | 状态 |
|---|---|---|
| P0 退出 | 配置、依赖、脚本、测试、回滚 | **NOT VERIFIED** |
| P1 退出 | 迁移、权限、备份、兼容 | **NOT VERIFIED** |
| P2 退出 | 解析样本、质量、上传安全 | **NOT VERIFIED** |
| P3 退出 | 原子发布、回滚、重建、删除一致 | **NOT VERIFIED** |
| P4 退出 | Recall/NDCG、ACL、降级 | **NOT VERIFIED** |
| P5 退出 | Rerank 质量、引用准确、降级 | **NOT VERIFIED** |
| P6 退出 | 真实评测、回归门禁、人工校准 | **BLOCKED** |
| P7 退出 | Trace、审计、告警、成本 | **NOT VERIFIED** |
| P8 退出 | 质量增益、无越权、无循环、可回退 | **BLOCKED** |
| P9 退出 | 图谱质量、证据链、隔离、增益 | **BLOCKED** |
| P10 退出 | 安全/质量/性能/灾备/运维评审 | **NOT VERIFIED** |

## 8. 资源与外部依赖

| 依赖 | 影响阶段 | 状态 | 负责人/条件 |
|---|---|---|---|
| DashScope API Key | P2/P3/P4/P5/P6/P8/P10 | **BLOCKED** | 项目负责人提供 |
| LLM Base URL | P5/P6/P8 | **BLOCKED** | 项目负责人提供 |
| Embedding Base URL | P3/P4/P6 | **BLOCKED** | 项目负责人提供 |
| Rerank Base URL | P5/P6 | **BLOCKED** | 项目负责人提供 |
| 真实调用预算 | P6/P10 | **BLOCKED** | 项目负责人批准 |
| 评测标注人力 | P6 | **NOT VERIFIED** | 需配置 |
| 容器/部署目标 | P10 | **NOT VERIFIED** | 需确认 |
| 合规/留存要求 | P1/P7/P10 | **NOT VERIFIED** | 需确认 |

## 9. 依赖变更控制

| 规则 | 状态 |
|---|---|
| 新增硬依赖必须更新本文档 | **PASS** |
| 跨阶段提前开发必须书面批准 | **PASS** |
| schema 变化必须先更新迁移设计 | **PASS** |
| 外部供应商变化必须记录数据出境/成本影响 | **PASS** |
| 依赖未满足时只能标记 BLOCKED，不得跳过门禁 | **PASS** |
| 不能因排期压力把 NOT VERIFIED 写成 PASS | **PASS** |

## 10. 当前依赖结论

**PASS**：P0-P10 的硬依赖、软依赖、关键路径、并行边界和外部依赖已梳理。

**FAIL**：当前没有任何阶段通过实施门禁。

**BLOCKED**：真实模型/评测依赖凭据与预算。

**NOT VERIFIED**：所有实施活动和阶段退出证据均未产生。
