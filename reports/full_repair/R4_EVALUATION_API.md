# R4 — Evaluation API 报告

- 状态：**PASS**
- 提交：`7acb3ab` feat(v2): add evaluation dataset and task APIs
- 分支：`feat/v2-full-product-repair`

## 新增接口

前缀 `/api/evaluation`，共新增 18 个路由。

### 评估数据管理
- `GET/POST /api/evaluation/datasets`（列表 / 创建）
- `GET/PUT/DELETE /api/evaluation/datasets/{dataset_id}`（详情 / 修改 / 删除）
- `GET/POST /api/evaluation/datasets/{dataset_id}/samples`（样本列表 / 添加）
- `POST /api/evaluation/datasets/{dataset_id}/samples/import`（批量导入）
- `DELETE /api/evaluation/datasets/{dataset_id}/samples/{sample_id}`（删除样本）

### 评估任务
- `GET/POST /api/evaluation/tasks`（列表 / 创建）
- `POST /api/evaluation/tasks/{task_id}/start`（启动）
- `GET /api/evaluation/tasks/{task_id}`（状态 / 进度）
- `GET /api/evaluation/tasks/{task_id}/results`（结果）
- `GET /api/evaluation/tasks/{task_id}/samples/{case_id}`（单条样本结果）
- `POST /api/evaluation/tasks/{task_id}/cancel`（取消）
- `DELETE /api/evaluation/tasks/{task_id}`（删除）

### 指标
- `GET /api/evaluation/metrics/catalog`（指标目录）

## 指标与状态区分

支持 Recall@K、Precision@K、MRR、NDCG、Faithfulness、Answer Relevancy、Context Precision、Context Recall、Citation Accuracy。严格区分：

- **本地确定性指标**：Recall@K、MRR、NDCG、Context Precision、Context Recall 等，由后端真实计算。
- **需真实 LLM Judge 的指标**：Faithfulness、Answer Relevancy、Citation Accuracy 等。
- **因 Provider 401 而 BLOCKED 的指标**：Judge 类，当前 `judge_metrics_status=NOT VERIFIED`。

评估任务状态机：`PENDING → RUNNING → COMPLETED / FAILED / CANCELLED`，任务执行记录持久化，失败可定位，防重复启动。

## 真实验证

通过真实服务联调：

1. 创建评估数据集（id=1）。
2. 批量导入 2 条样本（含 evidence_groups）。
3. 样本列表 total=2。
4. 创建任务 → status=PENDING。
5. 启动 → status=RUNNING → 等待后 status=COMPLETED，progress=2。
6. 查询结果：`hit_rate_at_5=1.0`、`mrr_at_5=1.0`、`ndcg_at_5=1.0`、`context_recall=1.0`，per_case 含真实命中与延迟；`degraded=true`、`rerank_statuses=[fallback_lexical]`、`answer_quality_status=NOT VERIFIED`、`judge_metrics_status=NOT VERIFIED`。

未用假数据填充评估报告，Judge 类指标如实标记未验证。

## 测试

`tests/test_evaluation_api.py`、`tests/test_evaluation.py` 覆盖数据集、样本、任务状态机、结果持久化等。

## 结论

评估 API 完整可用，真实任务端到端跑通，本地指标真实计算，Judge 指标如实标记。**PASS**。
