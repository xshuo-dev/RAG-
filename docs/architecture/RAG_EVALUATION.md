# RAG Studio V2 评测体系

- 文档版本：V2-DRAFT-1
- 覆盖阶段：P6 RAG Evaluation（并作为 P2-P10 的持续门禁）
- 状态：设计完成，未实施
- 实施状态：**NOT VERIFIED**
- 当前约束：不得用 Mock、历史压测数字或少量样例替代正式评测

## 1. 阶段目标

| 目标 | 状态 | 验收方向 |
|---|---|---|
| 数据集版本化 | **NOT VERIFIED** | 问题、证据、答案、标注、版本不可变 |
| 检索/重排评测 | **NOT VERIFIED** | Recall、Precision、MRR、NDCG |
| 答案质量评测 | **NOT VERIFIED** | Faithfulness、相关性、完整性 |
| 引用评测 | **NOT VERIFIED** | 引用精确率、召回率、支持度 |
| Agent 评测 | **NOT VERIFIED** | 任务成功率、工具正确率、成本 |
| CI 回归门禁 | **NOT VERIFIED** | 指标下降阻止发布 |
| 真实/模拟分层 | **NOT VERIFIED** | 证据标签不可混写 |

## 2. 现状分析

| 能力 | 现状 | 状态 | 证据 |
|---|---|---|---|
| 检索基线 | 8 条硬编码 QA，HitRate/MRR | **PARTIAL** | 脚本存在，真实调用未复跑 |
| 答案忠实度 | 无 | **FAIL** | 无 |
| 引用指标 | 无 | **FAIL** | 无 |
| 数据集管理 | 无 | **FAIL** | 硬编码于脚本 |
| 检索回归 | 无 | **FAIL** | 无 CI |
| 答案相关性 | 无 | **FAIL** | 无 |
| Agent 评测 | 无 | **FAIL** | 无 Agent |
| 性能数据 | 历史 Locust 报告 | **NOT VERIFIED** | 本次未复跑 |
| 成本数据 | 无 | **FAIL** | 无 token/成本记录 |
| LLM judge 校准 | 无 | **FAIL** | 无 |

现有脚本：`backend/scripts/eval_rag.py`。当前仅能作为设计参考，不能作为生产质量门禁。

## 3. 评测分层

```mermaid
flowchart TB
    DOC[Document Parsing Eval] --> CHUNK[Chunking Eval]
    CHUNK --> RET[Retrieval Eval]
    RET --> RR[Rerank Eval]
    RR --> GEN[Generation Eval]
    GEN --> CIT[Citation Eval]
    CIT --> AGENT[Agent Eval]
    RET --> PERF[Performance & Cost]
    RR --> PERF
    GEN --> PERF
    AGENT --> PERF
```

## 4. 指标设计

### 4.1 文档与切分

| 指标 | 定义 | 状态 |
|---|---|---|
| Parse Coverage | 可用文本字符/原文可提取字符 | **NOT VERIFIED** |
| Empty Page Rate | 空页占比 | **NOT VERIFIED** |
| Table Recall | 表格被正确识别的比例 | **NOT VERIFIED** |
| OCR Confidence | OCR 置信度分布 | **NOT VERIFIED** |
| Chunk Boundary Quality | 切分破坏语义边界的比例 | **NOT VERIFIED** |
| Duplicate Chunk Rate | 近重复块比例 | **NOT VERIFIED** |

### 4.2 检索与重排

| 指标 | 定义 | 状态 |
|---|---|---|
| Recall@K | 相关证据是否进入 Top K | **NOT VERIFIED** |
| Precision@K | Top K 中相关证据比例 | **NOT VERIFIED** |
| MRR | 第一个相关结果倒数排名 | **NOT VERIFIED** |
| NDCG@K | 分级相关性排序质量 | **NOT VERIFIED** |
| Rerank Delta | 重排前后 NDCG/MRR 变化 | **NOT VERIFIED** |
| Coverage | 子查询/多跳证据覆盖率 | **NOT VERIFIED** |

### 4.3 答案与引用

| 指标 | 定义 | 状态 |
|---|---|---|
| Faithfulness | 回答是否被证据支持 | **NOT VERIFIED** |
| Answer Relevance | 是否针对问题 | **NOT VERIFIED** |
| Completeness | 关键点是否覆盖 | **NOT VERIFIED** |
| Refusal Correctness | 无证据时是否正确拒答 | **NOT VERIFIED** |
| Citation Precision | 引用是否支持对应陈述 | **NOT VERIFIED** |
| Citation Recall | 关键陈述是否有引用 | **NOT VERIFIED** |
| Unsupported Claim Rate | 无证据陈述比例 | **NOT VERIFIED** |

### 4.4 Agent 与性能

| 指标 | 定义 | 状态 |
|---|---|---|
| Task Success | 任务是否完成 | **NOT VERIFIED** |
| Tool Accuracy | 工具选择/参数是否正确 | **NOT VERIFIED** |
| Steps | 平均 Agent 步数 | **NOT VERIFIED** |
| Human Handoff Rate | 人工接管比例 | **NOT VERIFIED** |
| p50/p95/p99 | 延迟分位数 | **NOT VERIFIED** |
| TTFT | 首 token 延迟 | **NOT VERIFIED** |
| Cost/Request | 单请求成本 | **NOT VERIFIED** |
| Failure Rate | 按错误码分类 | **NOT VERIFIED** |

## 5. 数据集治理

| 要求 | 状态 | 说明 |
|---|---|---|
| 数据集不可变版本 | **NOT VERIFIED** | `dataset_version` |
| 问题分类 | **NOT VERIFIED** | 事实、比较、多跳、时间、拒答、越权 |
| 证据标注 | **NOT VERIFIED** | chunk/page/version |
| 答案标注 | **NOT VERIFIED** | 可选参考答案 |
| 标注规范 | **NOT VERIFIED** | 多人一致性与仲裁 |
| 抽样策略 | **NOT VERIFIED** | 分层覆盖 |
| 训练/开发/测试隔离 | **NOT VERIFIED** | 防止调参污染 |
| 变更日志 | **NOT VERIFIED** | 谁、何时、为何 |
| 敏感数据 | **NOT VERIFIED** | 脱敏/隔离 |

建议分层：

| 层 | 用途 | 状态 |
|---|---|---|
| Smoke | 5-20 条，每次部署前 | **NOT VERIFIED** |
| Regression | 50-300 条，PR/阶段门禁 | **NOT VERIFIED** |
| Benchmark | 300+ 条，版本对比 | **NOT VERIFIED** |
| Adversarial | 越权、注入、拒答、误导 | **NOT VERIFIED** |
| Production Sampling | 脱敏真实问题回流 | **NOT VERIFIED** |

规模仅为建议，最终由项目负责人批准。

## 6. 评测执行架构

```mermaid
flowchart LR
    DS[(Versioned Dataset)] --> RUN[Eval Runner]
    SYS[RAG Config Snapshot] --> RUN
    RUN --> RET[Retrieval]
    RET --> GEN[Generation]
    GEN --> JUDGE[Judges]
    RUN --> PERF[Performance/Cost]
    JUDGE --> REPORT[Eval Report]
    PERF --> REPORT
    REPORT --> GATE[Release Gate]
    GATE -->|pass| PUB[Approve]
    GATE -->|fail| BLOCK[Block Release]
```

每次评测必须固定：

```text
code_commit
config_version
dataset_version
parser_version
chunker_version
embedding_profile
index_version
rerank_model
llm_model
prompt_version
judge_version
```

缺少任一快照的评测报告不得用于发布决策。

## 7. LLM-as-Judge 治理

| 要求 | 状态 | 说明 |
|---|---|---|
| Judge 提示版本化 | **NOT VERIFIED** | 可重现 |
| 人工校准集 | **NOT VERIFIED** | 抽样比较 |
| 偏差分析 | **NOT VERIFIED** | 长答案、语言、位置偏差 |
| 多 Judge 交叉 | **NOT VERIFIED** | 降低单模型偏差 |
| 置信区间 | **NOT VERIFIED** | 样本量与波动 |
| 成本限制 | **NOT VERIFIED** | Judge 自身成本 |
| 不可替代真实抽检 | **NOT VERIFIED** | 人工复核仍必需 |

## 8. 网关与阈值

阈值不预设为“合格”，须由项目负责人结合业务风险批准。

| 门禁 | 状态 | 规则 |
|---|---|---|
| 检索回归 | **NOT VERIFIED** | 相对批准基线下降超阈值则阻止 |
| 答案忠实度 | **NOT VERIFIED** | 低于业务阈值阻止 |
| 引用准确率 | **NOT VERIFIED** | 低于业务阈值阻止 |
| 拒答正确率 | **NOT VERIFIED** | 无证据场景不得编造 |
| 越权测试 | **NOT VERIFIED** | 任一越权即失败 |
| 性能成本 | **NOT VERIFIED** | 超出 SLO/预算阻止 |
| 安全回归 | **NOT VERIFIED** | 注入/泄漏用例失败即阻止 |

## 9. 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P6-01 | 定义评测数据 schema | P1 | **NOT VERIFIED** |
| P6-02 | 建立初始分层评测集 | P1/P3 | **NOT VERIFIED** |
| P6-03 | 实现检索/重排指标 | P4/P5 | **NOT VERIFIED** |
| P6-04 | 实现答案/引用评测 | P5 | **NOT VERIFIED** |
| P6-05 | 实现评测运行快照 | P0/P7 | **NOT VERIFIED** |
| P6-06 | 实现 LLM judge 校准流程 | P6-04 | **NOT VERIFIED** |
| P6-07 | 建立回归门禁 | P6-03/04 | **NOT VERIFIED** |
| P6-08 | 建立安全/拒答评测 | P1/P6-02 | **NOT VERIFIED** |
| P6-09 | 建立成本/性能报告 | P7 | **NOT VERIFIED** |
| P6-10 | 接入 CI/阶段验收 | P0/P6-07 | **NOT VERIFIED** |

## 10. 预计文件变更清单

仅为设计预估，未实施。

| 区域 | 预计文件/目录 | 状态 |
|---|---|---|
| 评测框架 | `backend/app/evaluation/` | **NOT VERIFIED** |
| 指标 | `backend/app/evaluation/metrics/` | **NOT VERIFIED** |
| 数据集 | `evaluation/datasets/` | **NOT VERIFIED** |
| 运行器 | `backend/app/evaluation/runner.py` | **NOT VERIFIED** |
| 报告 | `evaluation/reports/` | **NOT VERIFIED** |
| CI | `.github/workflows/eval.yml` 等 | **NOT VERIFIED** |
| 测试 | `backend/tests/evaluation/` | **NOT VERIFIED** |

## 11. 测试计划

| 测试 | 证据 | 状态 | 验收 |
|---|---|---|---|
| 指标算法单元 | `EV-M` | **NOT VERIFIED** | 已知样例正确 |
| 数据集 schema | `EV-M` | **NOT VERIFIED** | 非法数据拒绝 |
| 评测运行器集成 | `EV-I` | **NOT VERIFIED** | 同一快照可重复 |
| 真实检索评测 | `EV-R` | **BLOCKED** | 凭据与数据集批准 |
| 真实答案评测 | `EV-R` | **BLOCKED** | 凭据与预算批准 |
| Judge 校准 | `EV-I` | **NOT VERIFIED** | 与人工一致率达标 |
| 回归门禁 | `EV-I` | **NOT VERIFIED** | 下降时阻止发布 |
| 安全评测 | `EV-I` | **NOT VERIFIED** | 注入/越权用例有效 |

## 12. 验收条件

| 条件 | 状态 | 门禁 |
|---|---|---|
| 评测可重复 | **NOT VERIFIED** | 固定快照重跑结果稳定 |
| 数据集可追溯 | **NOT VERIFIED** | 版本、来源、标注人 |
| 指标覆盖 | **NOT VERIFIED** | 解析/检索/重排/答案/引用/性能 |
| 真实模型证据 | **BLOCKED** | 不得用 Mock 替代 |
| 回归阻断 | **NOT VERIFIED** | 失败即阻止 |
| 人工复核 | **NOT VERIFIED** | 有抽样与仲裁 |
| 成本透明 | **NOT VERIFIED** | 模型/Judge 成本可追踪 |

## 13. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 评测集过拟合 | **NOT VERIFIED** | 分层与隔离集 | 更换测试集版本 |
| Judge 偏差 | **NOT VERIFIED** | 人工校准/多 Judge | 回退人工评测 |
| 真实调用成本高 | **BLOCKED** | 抽样、预算、缓存 | 缩减集合并标记 BLOCKED |
| 指标噪声过大 | **NOT VERIFIED** | 置信区间/样本量 | 不放行 |
| 数据集泄漏 | **NOT VERIFIED** | 权限与脱敏 | 撤销版本 |
| 历史数据误用 | **NOT VERIFIED** | 明确来源和快照 | 禁止用于门禁 |

## 14. 结论

**PASS**：评测分层、指标、数据治理、证据分级、门禁和回滚已完成设计。

**FAIL**：当前没有专业级评测体系，只有 8 条检索脚本。

**BLOCKED**：真实检索、答案和引用评测缺少外部凭据与预算。

**NOT VERIFIED**：P6 未开始，任何质量阈值和效果声明均待验证。
