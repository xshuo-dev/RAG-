# P13 检索质量与评估结果

- 时间：2026-12-01
- 分支：`feat/v2-real-ai-e2e`
- 状态：PASS（检索与本地指标）/ BLOCKED（Judge 指标）

## 一、检索能力验证（真实请求）

对查询「七天无理由退货」分别以 dense / sparse / hybrid 三种模式检索，均真实命中：

| 模式 | 命中数 | 降级 | 说明 |
| --- | --- | --- | --- |
| dense | 5 | true（local_hash 降级） | 稠密检索真实执行 |
| sparse | 5 | true | 稀疏/词法检索真实执行 |
| hybrid | 5 | true | 融合检索真实执行 |

Hybrid 真实融合结果（前 3 名，含真实 score 与来源）：

| 排名 | score | doc_id | 文件 | 内容摘要 | rerank_score |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.06557 | 4 | policy.txt | 七天无理由退货政策说明… | 0.0（降级） |
| 2 | 0.06401 | 1 | after_sales.md | 退货流程 | 0.0（降级） |
| 3 | 0.06299 | 1 | after_sales.md | 用户提交退货申请后…退款… | 0.0（降级） |

- **Rerank**：真实链路存在，因凭据 401 降级为 `fallback_lexical`（词法重排），`rerank_status=fallback_lexical`，`degraded=true`，如实标注，未冒充真实 Rerank。
- **Embedding**：`embedding_profile=local_hash:v1:1024`，确定性降级，非云端语义模型，如实标注。
- **来源展示 / Score / 引用**：均真实返回。

## 二、RAG 质量评估（真实评估任务）

测试集：数据集 `P13-Eval-DS`，2 个样本（c1 退货条件、c2 电子发票），带 evidence_groups Ground Truth。任务 top_k=5、rerank_top_n=3，真实执行并持久化。

### 本地确定性指标（真实计算，无需 Judge）

| 指标 | 数值 | 计算方式 |
| --- | --- | --- |
| Hit@5 | **1.0** | 真实检索排序命中 |
| MRR@5 | **1.0** | 首个相关结果排名=1 |
| NDCG@5 | **1.0** | 真实排序归一化折损 |
| Context Precision@5 | **1.0** | 真实相关性标注 |
| Context Recall | **1.0** | 真实证据组覆盖 |
| 案例延迟中位 | 510.89 ms | 真实测量 |

逐样本：c1 `first_relevant_rank=1`、`context_recall=1.0`、`returned=3`；c2 同。均为本地确定性算法真实计算。

### 需真实 Judge 指标

| 指标 | 状态 | 原因 |
| --- | --- | --- |
| Faithfulness | NOT VERIFIED | 需真实 LLM Judge，凭据 401 |
| Answer Relevancy | NOT VERIFIED | 需真实 LLM Judge，凭据 401 |
| Citation Accuracy | NOT VERIFIED | 需真实 LLM Judge，凭据 401 |

评估结果 `judge_metrics_status=NOT VERIFIED`、`answer_quality_status=NOT VERIFIED`，如实标注，未伪造。

## 三、结论

- 检索（dense/sparse/hybrid/融合/Rerank 降级）：**PASS**（真实实现，降级透明）。
- 本地确定性评估指标：**PASS**（真实计算并持久化）。
- Judge 类指标：**NOT VERIFIED**（凭据 BLOCKED）。
