# 本地降级模式说明

- 日期：2026-12-01
- 适用场景：DeepSeek 额度耗尽、DashScope 无独立 Key、不得产生付费调用
- 原则：本地能力必须明确标注为确定性 / 模拟能力，不得冒充云端 AI

## 1. Provider 状态机

| 状态 | 含义 | 是否代表真实外部调用成功 |
| --- | --- | --- |
| `AVAILABLE` | 真实调用成功 | 是 |
| `CONFIGURED` | 凭据已配置，尚未验证 | 否 |
| `QUOTA_EXHAUSTED` | 账户额度 / 余额不足 | 否 |
| `AUTH_ERROR` | 鉴权或权限失败 | 否 |
| `DEGRADED` | 可用但降级，或瞬时故障 | 否（需看 `degradation_note`） |
| `DISABLED` | 显式禁用或端点 / 模型不可用 | 否 |
| `BLOCKED` | 未配置凭据，无法调用 | 否 |
| `NOT VERIFIED` | 无法验证（如 Judge 无凭据） | 否 |

状态由 `backend/app/services/provider_gateway.py` 统一生成，
前端 `StatusTag.vue` 已支持上述全部状态。

## 2. 当前能力矩阵

| 能力 | 当前实现 | 状态 | 证据 |
| --- | --- | --- | --- |
| Embedding | `local_hash`（确定性哈希，1024 维） | PASS（本地） | `EMBEDDING_PROVIDER=local_hash`；P23 端到端测试使用真实 Milvus + local_hash |
| Rerank | `lexical` 降级（词法重叠，非学习式模型） | PASS（本地） | `test_rerank_circuit.py`；检索 Trace 记录 `lexical_configured` / `fallback_lexical` |
| 确定性评估 | Recall@K / Precision@K / MRR / NDCG 等 | PASS | `tests/test_evaluation.py`、`tests/test_evaluation_api.py` |
| Agent 回答 | 提取式回答（逐句引用，不生成） | PASS（本地） | `test_p23_e2e.py`：`llm.attempted is False`，回答来自真实检索片段 |
| Chat | 真实 LLM 不可用时返回结构化错误 | PASS（诚实失败） | SSE `provider_blocked` / `provider_auth` / `provider_quota` |
| Judge 指标 | 需要真实 DashScope LLM | NOT VERIFIED / BLOCKED | 无有效 DashScope Key 时返回 `BLOCKED`，不伪造分数 |
| OCR | 需要真实 DashScope 多模态模型 | BLOCKED | 无 Key 时 `ocr_blocked`，不伪造识别文本 |
| 云端 Embedding | 需要 DashScope Key | BLOCKED | 未配置独立 DashScope Key |
| 云端 Rerank | 需要 DashScope Key | BLOCKED | 同上 |

## 3. 本地能力的边界

### 3.1 `local_hash` Embedding

- 基于分词 + BLAKE2b 哈希 + 符号投影，维度固定 1024；
- 能稳定支撑本地检索与回归测试；
- **不是**语义向量模型，不理解同义词、上下文或跨语言语义；
- 不得在报告、UI 或对外材料中标记为“云端 Embedding”或“语义模型”。

### 3.2 `lexical` Rerank

- 基于词元重叠、密度与短语命中；
- **不是** cross-encoder / 学习式 reranker；
- 熔断或凭据缺失时自动启用，并在 Trace 中记录真实降级原因。

### 3.3 确定性评估

- Recall@K、Precision@K、MRR、NDCG 等由本地公式计算，输入为真实检索结果；
- Faithfulness、Answer Relevancy、Citation Accuracy 等 Judge 指标必须依赖真实 LLM；
- 两者在 API 与报告中严格分开，不使用本地规则冒充 Judge。

### 3.4 Agent 提取式回答

- 仅从检索到的原文句子中抽取并附带引用编号；
- 不生成新事实；
- Trace 中 `llm.attempted=false`，`answer_mode=extractive`。

## 4. Chat 行为

当 `LLM_PROVIDER=deepseek` 且无可用额度时：

1. `resolve_llm_provider()` 正常解析配置；
2. 真实请求返回 402 / `Insufficient Balance`；
3. SSE 返回 `error` 事件，`code=provider_quota`，`status=BLOCKED`；
4. 不输出任何伪造回答，不写入“成功”指标。

当 Key 缺失时：

1. `ProviderBlocked`；
2. SSE 返回 `provider_blocked`；
3. Metrics 记录 `llm_requests_total{result="blocked"}`。

## 5. 验收结论

| 项目 | 结论 |
| --- | --- |
| 本地 Embedding / Rerank / 确定性评估 / 提取式 Agent | **PASS** |
| 真实云端 LLM / Embedding / Rerank / OCR / Judge | **BLOCKED**（凭据或额度） |
| 是否将本地能力冒充云端 AI | **否** |
| 是否伪造模型回答 | **否** |
