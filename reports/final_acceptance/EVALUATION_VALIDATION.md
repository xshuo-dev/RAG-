# Evaluation 专项验收报告

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：只读审查指标实现 + 真实评估任务执行
- 证据：`evidence/flow_CD.txt`（D 段）、`app/evaluation/metrics.py`、`app/evaluation/runner.py`、`app/services/evaluation_service.py`

## 一、评估功能完整性

| 能力 | 实现 | 验证 | 结论 |
| --- | --- | --- | --- |
| 数据集 CRUD | 真实（`EvaluationDataset`） | `D-dataset: id=2` | PASS |
| 样本管理 | 真实（`EvaluationSample`） | `D-samples: total=2` | PASS |
| 样本导入 | 真实（import 接口） | 接口存在并可用 | PASS |
| 评估任务创建 | 真实 | `D-task: id=2 status=PENDING` | PASS |
| 任务执行 | 真实（线程执行 `evaluate_dataset`） | `D-status: COMPLETED progress=2` | PASS |
| 任务状态流转 | PENDING→RUNNING→COMPLETED/FAILED | 真实流转 | PASS |
| 评估结果持久化 | `results_json` 落库 | 结果可查 | PASS |
| 历史结果查询 | `tasks/{id}/results` | 可查 | PASS |

任务执行、状态流转、结果持久化、历史查询均真实，非空实现。**PASS**。

## 二、指标逐项核实

代码将指标明确分为两类（`app/services/evaluation_service.py`）：

- **本地确定性指标** `LOCAL_METRICS`：`hit_rate_at_k`、`mrr_at_k`、`ndcg_at_k`、`context_precision_at_k`、`context_recall`
- **需真实 LLM Judge 指标** `JUDGE_METRICS`：`faithfulness`、`answer_relevancy`、`citation_accuracy`

逐一核实计算公式、输入数据与结果来源：

| 指标 | 类别 | 公式实现 | 输入来源 | 验证结果 | 结论 |
| --- | --- | --- | --- | --- | --- |
| Recall@K（context_recall） | 本地确定性 | `context_recall(texts, groups)`，基于证据组覆盖 | 真实检索文本 + 样本证据组 | `ctxrecall=1` | PASS |
| Precision@K（context_precision_at_k） | 本地确定性 | `context_precision(relevance, k)` | 真实相关性标注 | `ctxprec@5=0.6667` | PASS |
| MRR（mrr_at_k） | 本地确定性 | `mrr_at_k(relevance, k)` | 真实排序 | `mrr@5=1` | PASS |
| NDCG（ndcg_at_k） | 本地确定性 | `ndcg_at_k(relevance, k)` | 真实排序 | `ndcg@5=1` | PASS |
| Hit@K（hit_rate_at_k） | 本地确定性 | `hit_rate_at_k(relevance, k)` | 真实排序 | `hit@5=1` | PASS |
| Faithfulness | 需 LLM Judge | 未在本地计算 | 需真实 LLM | `NOT VERIFIED` | NOT VERIFIED |
| Answer Relevancy | 需 LLM Judge | 未在本地计算 | 需真实 LLM | `NOT VERIFIED` | NOT VERIFIED |
| Context Precision / Recall | 已含于本地确定性 | 见上 | — | 已计算 | PASS |
| Citation Accuracy | 需 LLM Judge | 未在本地计算 | 需真实 LLM | `NOT VERIFIED` | NOT VERIFIED |

- **本地确定性指标**：公式在 `app/evaluation/metrics.py` 中真实实现（`hit_rate_at_k`、`mrr_at_k`、`ndcg_at_k`、`context_precision`、`context_recall`、`citation_metrics` 等），`runner.py` 第 127–149 行真实调用并聚合，输入为真实检索结果与样本标注，结果真实持久化。**PASS**。
- **Judge 指标**：`evaluation_service.py` 第 299 行将 `judge_metrics_status` 设为 `BLOCKED`（无凭据）或 `NOT VERIFIED`。当前 DashScope 凭据 401，Judge 指标**未真实计算**，代码如实标注，未伪造。**NOT VERIFIED**。

## 三、真实性区分结论

| 类别 | 状态 |
| --- | --- |
| 本地确定性计算（Recall/Precision/MRR/NDCG/Hit） | PASS（真实计算） |
| 真实 LLM Judge 计算（Faithfulness/Relevancy/Citation） | NOT VERIFIED（凭据 BLOCKED，未伪造） |
| Provider BLOCKED（DashScope 401） | BLOCKED |

评估系统本地确定性指标真实计算、真实持久化、真实可查；Judge 类指标因真实凭据缺失如实标记为未验证，未用 Mock 冒充。**整体 PARTIAL**（本地指标 PASS，Judge 指标 NOT VERIFIED）。
