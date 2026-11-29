# V2 阶段编号权威映射

- 状态：**PASS**
- 生效日期：2026-11-27
- 适用范围：本次 P0–P10 连续开发授权

本次授权编号是唯一执行口径。旧治理文档中的细分编号保留为历史设计，不再作为开发门禁名称。

| 本次编号 | 阶段 | 旧文档对应 | 主要依赖 |
|---|---|---|---|
| P0 | 工程治理与安全基线 | 旧 P0 + 旧 P1 基础部分 | 恢复基线 |
| P1 | Document Intelligence | 旧 P2 | P0 |
| P2 | Knowledge Processing | 旧 P3 + 旧 P1 数据基础 | P0/P1 |
| P3 | Advanced Retrieval | 旧 P4 + 旧 P5 | P1/P2 |
| P4 | Agentic RAG | 旧 P8 | P3 + P6/P7 基础 |
| P5 | Graph RAG（可选） | 旧 P9 | P2/P3/P6 |
| P6 | RAG Evaluation | 旧 P6 | P1–P3 |
| P7 | Observability | 旧 P7 | P0（可在 Agent 前完成） |
| P8 | 生产部署与安全 | 旧 P10 | P0/P6/P7 |
| P9 | 前端产品完善 | 新增 | P1–P8 API |
| P10 | 最终验收 | 新增 | P0–P9 |

## 执行顺序说明

实际实施按依赖调整为：P0 → P1 → P2 → P3 → P6/P7 → P4 → P5 → P8 → P9 → P10。

- P6 评测基线在 P3 后立即建立。
- P7 观测基础在 P4 Agent 前完成。
- P5 Graph RAG 保持可选，任何故障必须回退普通 Hybrid RAG。
- P9 每个界面必须绑定真实后端 API，不得只做静态页面。
