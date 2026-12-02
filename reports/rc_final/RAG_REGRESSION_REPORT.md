# RAG 核心功能回归报告（RCF-07）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 结论：**PASS（本地确定性链路）/ BLOCKED（真实云端能力）**

## 1. 端到端回归

证据：`reports/rc_final/evidence/rag_e2e_result.json`。

在隔离测试知识库中执行真实 HTTP 流程：

1. 上传 `rcfinal-e2e-20261202112821.txt`
2. 解析完成，状态 `ready`
3. 生成 1 个 Chunk，`index_status=published`
4. 执行 Hybrid Retrieval
5. 命中测试文档
6. 删除测试文档，Chunk 归零

| 阶段 | 结果 | 状态 |
| --- | --- | --- |
| 文档上传 | document id 6，HTTP 成功 | PASS |
| 解析 | `parser_status=parsed`，质量分 1.0 | PASS |
| 分块 | 1 chunk，内容含测试标记 | PASS |
| 索引 | `active_version_id=9`，`published` | PASS |
| 检索 | 返回 3 条来源，测试文档为 top1 | PASS |
| 删除 | 文档删除成功，Chunk 归零 | PASS |

## 2. 检索链路明细

| 指标 | 值 |
| --- | --- |
| dense_hits | 9 |
| sparse_hits | 1 |
| fused_candidates | 9 |
| after_diversity | 5 |
| selected | 3 |
| rerank_status | `fallback_lexical_provider_blocked` |
| embedding_profile | `local_hash:v1:1024` |
| degraded | true |

结论：

- Dense、Sparse、RRF 融合、多样性裁剪、Top-N 选择均真实执行。
- Rerank 因 DashScope Key 缺失走 lexical 降级，响应明确标记降级，未伪装为真实模型重排。
- Embedding 为 `local_hash`，属于本地确定性能力，不等同于云端语义 Embedding。

## 3. 多轮补检与引用

- Chat 接口支持多轮消息与会话持久化。
- 检索证据通过 sources 返回，引用与来源可追溯。
- Agent 编排包含 Planner、工具调用、证据评估、补检与停止条件；LLM 不可用时使用
  `extractive_answer`（逐句抽取并附引用），属于本地确定性回答，不是 LLM 生成。
- 普通 Chat 在 LLM 不可用时返回 SSE `provider_blocked` 错误，不生成伪造回答。
- 真实 LLM 生成因额度不足 BLOCKED，未使用 Mock 回答。

## 4. Evaluation

证据：`reports/rc_final/evidence/evaluation_result.json`。

任务 `RC-FINAL-EVAL-20261202112843`（id=3）：

- 状态：`COMPLETED`
- 进度：2 / 2
- 数据集：`VA-DS-20261130202531`，2 条样本

| 指标 | 值 | 来源 |
| --- | --- | --- |
| hit_rate@10 | 1.0 | 本地确定性计算 |
| MRR@10 | 1.0 | 本地确定性计算 |
| NDCG@10 | 1.0 | 本地确定性计算 |
| context_precision@10 | 0.3333 | 本地确定性计算 |
| context_recall | 1.0 | 本地确定性计算 |
| faithfulness | null / BLOCKED | 需 LLM Judge |
| answer_relevancy | null / BLOCKED | 需 LLM Judge |
| citation_accuracy | null / BLOCKED | 需 LLM Judge |

Judge 指标保持 `BLOCKED`，没有用 0 或本地规则冒充真实 LLM 评分。

## 5. Trace

- Trace 由真实 HTTP 请求生成，记录请求 ID、路径、状态码、耗时。
- 检索 Trace 记录 dense/sparse/fused/selected、rerank 状态与 embedding profile。
- 未发现固定模板或硬编码步骤。
- 真实 LLM Token 字段在无成功响应时为空/未验证，未虚构 Token 与延迟。

## 6. 状态

| 能力 | 状态 |
| --- | --- |
| 文档上传/解析/分块/索引 | PASS |
| Dense 检索 | PASS |
| Sparse/BM25 | PASS |
| Hybrid + RRF | PASS |
| 多样性裁剪 | PASS |
| Rerank（真实模型） | BLOCKED（无 Key） |
| Rerank（lexical 降级） | PASS |
| 引用与来源 | PASS |
| 多轮会话与消息持久化 | PASS |
| 普通 Chat LLM 回答 | BLOCKED（SSE provider_blocked） |
| Agent 检索流程 | PASS（本地降级） |
| Evaluation 本地指标 | PASS |
| Evaluation LLM Judge | BLOCKED |
| 真实云端 Embedding | BLOCKED |
