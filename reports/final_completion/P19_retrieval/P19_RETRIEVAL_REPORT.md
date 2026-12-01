# P19 — 检索基准与多策略对比（完成报告）

阶段分支：`feat/v2-completion-p19-retrieval`
基线提交：`6751d62`（P18）

## 目标
建立可重复、可对照的检索基准，在**隔离环境**用真实分块与真实向量检索，
对比多种检索策略的确定性指标，为后续检索优化提供基线；不触碰生产数据，
不伪造真实云端能力。

## 交付内容

### 1. 基准数据集（`evaluation/datasets/retrieval-benchmark-v1.json`）
- 13 条用例，覆盖 8 类场景：
  simple(2) / multi_condition(2) / cross_doc(2) / synonym(2) /
  multi_hop(2) / long(1) / ambiguous(1) / no_answer(1)。
- 语料为 `backend/data/samples/` 下 4 份真实中文商品/售后文档。
- `no-answer-quantum` 标记 `should_refuse=true`，不参与命中类指标计算，
  用于验证“无答案应拒答”的分支。
- ground truth（`evidence_groups`）固定，不允许为跑分而修改。

### 2. 基准引擎（`backend/app/evaluation/retrieval_benchmark.py`）
- `STRATEGIES = dense / sparse / hybrid / weighted / hybrid_rerank`。
- `_build_isolated_index`：把样本解析→分块→真实嵌入（当前 `local_hash:v1:1024`）
  →写入**独立隔离集合**（临时 Milvus 路径），含 `dense` 向量字段。
- `_run_strategy`：分别执行稠密检索、BM25 稀疏检索、RRF 混合、加权融合，
  以及“混合+重排”；重排在凭据缺失时**降级 lexical** 并记录 `fallback_lexical`。
- `_metrics_for_cases`：按策略聚合 HitRate@K / MRR@K / NDCG@K /
  ContextPrecision@K / ContextRecall（均为确定性计算）。
- `run_benchmark(...)`：返回数据集信息、索引信息、嵌入画像、各策略指标与逐例明细。

### 3. 测试（`backend/tests/test_retrieval_benchmark.py`）
- 隔离 `milvus_db_path`，不触碰生产库。
- 校验 5 种策略均产出 `[0,1]` 区间指标、13 条用例、类别覆盖与 `should_refuse` 分支。

## 真实基准结果（本次实跑）

- 环境：容器 `rag-dev`，隔离 Milvus 路径 `/tmp/p19_bench.db`，集合 `p19_bench_chunks`。
- 索引：17 chunks / 4 docs；嵌入画像 `local_hash:v1:1024`（真实本地确定性嵌入）。
- 用例：13 条；`no_answer` 1 条不参与指标。

| 策略 | HitRate@10 | MRR@10 | NDCG@10 | ContextPrecision@10 | ContextRecall |
| --- | --- | --- | --- | --- | --- |
| dense | 0.9167 | 0.8750 | 0.8826 | 0.1083 | 1.0000 |
| sparse | 0.9167 | 0.8611 | 0.8750 | 0.3176 | 1.0000 |
| hybrid | 0.9167 | 0.9167 | 0.9064 | 0.1083 | 1.0000 |
| weighted | 0.9167 | 0.9167 | 0.9064 | 0.1083 | 1.0000 |
| hybrid_rerank | 0.9167 | 0.9167 | 0.9100 | 0.1083 | 1.0000 |

原始结果 JSON：`reports/final_completion/evidence/p19_benchmark_result.json`。

观察：
- 混合/加权/RRF 的 MRR、NDCG 高于单一 dense 或 sparse，融合有效。
- sparse 的 ContextPrecision 明显高于 dense（BM25 对关键词更聚焦）。
- 重排当前为 lexical 降级（DashScope rerank 无有效凭据 → BLOCKED），
  NDCG 仅小幅提升，符合降级预期。

## 能力状态

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| 基准引擎 / 隔离索引 | PASS | 真实分块 + 真实 Milvus 检索 |
| 本地确定性指标 | PASS | HitRate/MRR/NDCG/Precision/Recall 真实计算 |
| 多策略对比 | PASS | 5 策略全部跑通 |
| 云端 Embedding | BLOCKED | 无有效 DashScope 凭据；当前 `local_hash`，非真实云端嵌入 |
| 云端 Rerank | BLOCKED | 无有效凭据；`hybrid_rerank` 降级 lexical |

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | PASS（All checks passed） |
| P19 专项测试 | `pytest tests/test_retrieval_benchmark.py -q` | PASS（2 passed） |
| 后端全量测试 | `python -m pytest -q` | PASS（174 passed, 2 warnings） |
| 基准实跑 | `run_benchmark(...)` | PASS（5 策略指标产出） |

## 约束遵守
- 未修改生产 Milvus / SQLite / 上传文件 / 备份。
- 基准使用隔离临时库与本地样本，ground truth 未改动。
- 未切换 Embedding Provider，未触发全量重建索引。
- 云端能力缺失一律 BLOCKED，未用 Mock 或 `local_hash` 冒充真实云端调用。

## 结论
P19 交付完成：检索基准与多策略对比引擎可重复运行，指标真实、可对照。
真实云端 Embedding/Rerank 仍 **BLOCKED**（凭据缺失），不计入 PASS。
