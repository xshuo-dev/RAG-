# P6 — RAG Evaluation 阶段验收报告

- 报告日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 上游阶段：P3 `89dac36`
- 阶段代码提交：`d06cb386c1735f9d38ed937cfcf93b1e9ef94a09`
- 证据快照提交：本报告与 `evaluation/reports/20261127-local-baseline.json` 同批入库
- 阶段状态：**PASS（检索评测与门禁）/ BLOCKED（真实答案质量）**

## 1. 阶段目标

建立可版本化、可重复、可门禁的 RAG 检索评测基线：

1. 评测数据集版本化与严格 schema。
2. HitRate@K、MRR@K、NDCG@K。
3. Context Precision / Context Recall。
4. 引用合法性、引用精确率、引用召回率（代理指标）。
5. 固定运行快照（代码、配置、数据集哈希、Embedding Profile、Prompt 哈希）。
6. 回归门禁：指标低于批准基线即 FAIL。
7. 明确区分真实答案质量（需 LLM）与本地检索评测。

## 2. 实施内容

| 模块 | 文件 | 说明 |
|---|---|---|
| 评测包 | `backend/app/evaluation/__init__.py` | 评测模块入口 |
| 数据 schema | `backend/app/evaluation/schema.py` | 版本、唯一 case id、证据组校验、SHA-256 |
| 指标 | `backend/app/evaluation/metrics.py` | HitRate/MRR/NDCG/Context P/R/引用指标 |
| 运行器 | `backend/app/evaluation/runner.py` | 真实检索、快照、指标、门禁、JSON 报告 |
| 数据集 | `evaluation/datasets/ecommerce-policy-v1.json` | 11 条：10 条可回答 + 1 条越界拒答 |
| 基线 | `evaluation/baselines/retrieval-baseline-v1.json` | 回归门禁下限，不冒充生产质量 |
| 证据 | `evaluation/reports/20261127-local-baseline.json` | 一次真实本地运行快照 |
| 测试 | `backend/tests/test_evaluation.py` | schema、指标、runner、门禁 |

### 2.1 指标定义

| 指标 | 定义 |
|---|---|
| HitRate@K | Top K 中存在“满足全部证据组”的 chunk 的 case 比例 |
| MRR@K | 第一个满足全部证据组 chunk 的倒数排名均值 |
| NDCG@K | 二值相关性下的排序质量 |
| Context Precision@K | 相关 chunk 数 / 实际返回 chunk 数（最多 K） |
| Context Recall | 被 Top K 文本覆盖的证据组数 / 证据组总数 |
| Citation Validity | 回答中的 `[n]` 是否都在来源范围内 |
| Citation Precision | 被引用来源中满足全部证据组的比例（代理指标） |
| Citation Recall | 被引用来源覆盖的证据组比例（代理指标） |

证据组示例：

```json
"evidence_groups": [["7 天", "7天"], ["无理由"]]
```

匹配前去除空白并忽略大小写，因此 `7 天` 与 `7天` 等价。

### 2.2 运行快照

每次运行固定记录：

- `code_commit`、`code_dirty`
- `dataset_sha256`
- `embedding_provider` / `embedding_profile`
- `rerank_provider` / `llm_provider` / `llm_model`
- `index_collection`
- `chunk_size` / `chunk_overlap`
- `prompt_sha256`

`code_dirty=true` 时报告不得用于发布决策。

### 2.3 回归门禁

`run_gate` 逐项比较实际指标与基线：

```text
actual + tolerance < minimum  =>  FAIL
缺少指标                       =>  FAIL
```

当前基线容差为 `0.02`。

## 3. 真实本地评测结果

环境：本地 SQLite `0002`、Milvus Lite、`EMBEDDING_PROVIDER=local_hash`
（**EV-S 模拟向量**，不是真实语义模型），无外部 API 调用。

证据文件快照：`code_commit=d06cb386...`、`code_dirty=false`、`gate=PASS`。

检索范围：

```text
kb_ids=[1], version_ids=[1], resolved_doc_ids=[1]
```

数据集：`ecommerce-policy@1.0.0`，11 条（10 条计分 + 1 条负例）。

| 指标 | 结果 | 状态 |
|---|---:|---|
| HitRate@12 | 1.0000 | **PASS** |
| MRR@12 | 1.0000 | **PASS** |
| NDCG@12 | 1.0000 | **PASS** |
| Context Precision@12 | 0.2000 | **PASS（基线 0.15）** |
| Context Recall | 1.0000 | **PASS** |
| case latency median | 6.05 ms | **PASS（仅本地小数据）** |
| 回归门禁 | PASS | **PASS** |
| 真实答案质量 | — | **BLOCKED** |

重要说明：

- 当前知识库只有 1 个文档、5 个 chunk；Top 12 会返回全部 chunk，
  因此 HitRate/MRR/NDCG 满分**不能**外推为生产质量。
- `context_precision=0.2` 反映“每案返回 5 个 chunk，其中 1 个完全满足证据组”，
  是小语料下的真实值，不是人为美化。
- Rerank 无凭据，运行时降级为 lexical，报告中 `rerank_statuses=["fallback_lexical"]`。

## 4. 引用与答案质量

| 能力 | 状态 | 证据 |
|---|---|---|
| 引用编号合法性 | **PASS** | 单元测试 `EV-M` |
| 引用精确率/召回率函数 | **PASS** | 单元测试 `EV-M` |
| 真实 LLM 答案引用质量 | **BLOCKED** | 无 `DASHSCOPE_API_KEY` |
| Faithfulness / Answer Relevance | **BLOCKED** | 需真实 LLM 与人工/Judge 标注 |
| LLM-as-Judge 校准 | **NOT VERIFIED** | 本阶段未建立 |
| 越界拒答正确率 | **NOT VERIFIED** | 当前检索无证据充分性阈值；负例只记录，不计分 |

负例 `out-of-scope-membership` 在报告中标记为 `NOT VERIFIED`，原因已写入 `per_case`，
不得计为 PASS。该能力依赖 P4 Agent 的证据充分性与停止条件。

## 5. 自动化验证

| 项目 | 命令 | 结果 | 状态 |
|---|---|---|---|
| Ruff | `..\.venv\Scripts\python.exe -m ruff check app tests` | All checks passed | **PASS** |
| 后端测试 | `..\.venv\Scripts\python.exe -m pytest -q` | 75 passed | **PASS** |
| 数据集加载/哈希 | 单元测试 | 通过 | **PASS** |
| 非法数据集拒绝 | 单元测试 | 通过 | **PASS** |
| 指标已知值 | 单元测试 | 通过 | **PASS** |
| 门禁下降阻断 | 单元测试 | 通过 | **PASS** |
| 真实本地评测 | `python -m app.evaluation.runner` | 见第 3 节 | **PASS** |

复现命令：

```powershell
Set-Location E:\RAG-Studio\backend
..\.venv\Scripts\python.exe -m app.evaluation.runner `
  --out ..\evaluation\reports\20261127-local-baseline.json
```

## 6. 限制与风险

| 风险 | 状态 | 说明 |
|---|---|---|
| 小语料导致指标虚高 | **PASS（已披露）** | 1 文档/5 chunk，禁止外推 |
| local_hash 非语义向量 | **PASS（已标注 EV-S）** | 真实 Embedding BLOCKED |
| 无真实 Rerank | **BLOCKED** | 降级 lexical 已记录 |
| 无真实答案/Judge | **BLOCKED** | 无凭据与预算 |
| 评测集规模不足 | **PARTIAL** | 11 条仅作 smoke/回归基线；需扩充分层集 |
| 数据集可能过拟合 | **NOT VERIFIED** | 后续需独立测试集与版本对比 |

## 7. 回滚方案

- 本阶段仅新增评测包、数据与报告，无数据库变更。
- 回滚：`git revert <P6-SHA>`。
- 不影响 P0–P3 运行路径；评测模块不进入生产请求链路。

## 8. 验收结论

- 版本化数据集、检索指标、引用指标函数、运行快照与回归门禁：**PASS**。
- 真实检索评测：**PASS（EV-S/local_hash，小语料）**。
- 真实答案质量与 Judge：**BLOCKED**。
- 越界拒答：**NOT VERIFIED**，转 P4 证据充分性实现。
