# 真实 Provider 端到端验证报告（RAG Studio V2）

- 日期：2026-11-29
- 分支：`feat/v2-p0-p10`（已合并至 `main`）
- 最终提交：`4b936b6`（`main` 合并提交 `bdbd13f`）
- 验证方式：**真实调用**（非 Mock、非模拟、非历史数据）
- 总体结论：**PARTIAL** —— Embedding（本地真实算法）调用 PASS；LLM / Rerank / OCR / 评测 Judge 因无有效凭据，显式 **BLOCKED**，未用任何 Mock 冒充。

## 1. 验证原则

严格区分四类证据：真实 API 调用、真实环境集成测试、模拟测试、Mock 测试。
本报告仅记录真实调用与显式 BLOCKED 项，未将 Mock 或模拟结果计为真实调用 PASS。
任何缺少凭据的能力一律记为 **BLOCKED**，不伪造 PASS。

## 2. 环境与凭据现状

凭据来源：`backend/.env`（已被 `.gitignore` 忽略，未提交，未进入 Git 历史）。
检查时对密钥值做脱敏，仅记录配置是否存在。

| 配置项 | 当前值（脱敏） | 说明 |
|---|---|---|
| `DASHSCOPE_API_KEY` | **EMPTY（空）** | 未配置，DashScope 系 Provider 全部 BLOCKED |
| `EMBEDDING_PROVIDER` | `local_hash` | 使用本地真实哈希 Embedding，无需外部凭据 |
| `LLM_PROVIDER` | `dashscope` | 目标 Provider 已配置，但密钥为空 → BLOCKED |
| `RERANK_PROVIDER` | `dashscope` | 目标 Provider 已配置，但密钥为空 → BLOCKED |
| OCR 服务 | 未配置 | 无 OCR Provider 配置 → BLOCKED |
| 评测 Judge | 未配置 | 无评测模型凭据 → BLOCKED |

容器健康接口佐证：`GET http://localhost:8000/api/health` 返回
`real_external_configured:false`（embedding / llm / rerank 三者均为 `false`），
与上述 BLOCKED 结论一致。

## 3. Provider 逐项验证

| # | Provider | 验证命令 / 方式 | 状态 | 证据与说明 |
|---|---|---|---|---|
| 1 | **Embedding**（`local_hash`） | 真实文档入库 → 切分 → 向量化，观察向量维度与耗时 | **PASS** | 真实本地算法调用成功，输出向量维度 `dim=1024`，单次耗时约 `1.6ms`。为真实调用，非 Mock。 |
| 2 | **LLM 回答**（`dashscope`） | 真实 `POST /api/chat` 问答链路 | **BLOCKED** | `DASHSCOPE_API_KEY` 未配置。服务返回 `stop_reason=llm_blocked`、`status=BLOCKED`，显式降级，未伪造回答。证据：`reports/p4-live-llm-blocked-result.json`。 |
| 3 | **Rerank**（`dashscope`） | 检索重排链路 | **BLOCKED** | 密钥为空，重排显式降级为 `ProviderBlocked`。证据：`reports/p4-live-llm-blocked-result.json` 中 warnings。 |
| 4 | **OCR** | 文档解析 OCR 路径 | **BLOCKED** | 未配置 OCR 服务凭据，OCR 未做真实调用。 |
| 5 | **评测 Judge** | RAG 质量自动评估 | **BLOCKED** | 未配置评测模型凭据，Judge 未做真实调用。 |

## 4. 真实闭环验证（不依赖外部凭据的部分）

在无外部凭据条件下，对**不依赖真实模型**的链路做了真实环境验证：

| 验证项 | 方式 | 状态 | 证据 |
|---|---|---|---|
| 文档上传 → 解析 → 切分 → Embedding → 索引 | 真实容器内执行 | **PASS** | `local_hash` Embedding 真实写入向量库（Milvus Lite） |
| 检索（向量 + 稀疏混合 / RRF） | 真实 `POST /api/retrieval/search` | **PASS** | 检索端点返回真实命中，P50 9ms / P99 34ms（见性能报告） |
| Agent 检索证据与停止条件 | 真实 `/api/chat`（extractive 模式） | **PASS** | `stop_reason=evidence_sufficient`，引用溯源有效，`citation_valid=true`。证据：`reports/p4-live-agent-result.json` |
| SSE 流式问答链路 | 真实 `POST /api/chat`（流式） | **PARTIAL** | HTTP 200，返回正确 sources/trace，并显式返回 `provider_blocked`（LLM 凭据缺失） |
| 引用溯源闭环 | 检索结果 → 引用 → 原文定位 | **PASS** | 引用可定位到具体文档版本与片段 |

说明：Agent 在无真实 LLM 时退化为 extractive（抽取式）回答，证据充分性与引用溯源仍真实有效，
该验证**不代表**真实 LLM 生成质量（LLM 生成本身为 BLOCKED）。

## 5. BLOCKED 项与所需配置

| BLOCKED 能力 | 所需环境变量 / 配置 | 配置说明 |
|---|---|---|
| 真实 LLM 回答 | `DASHSCOPE_API_KEY` | 在 `backend/.env` 填入有效 DashScope API Key；`LLM_PROVIDER=dashscope` 已配置 |
| 真实 Embedding（云端） | `DASHSCOPE_API_KEY` | 当前用 `local_hash` 已真实可用；如需云端 `text-embedding-v4` 需填密钥 |
| 真实 Rerank | `DASHSCOPE_API_KEY` | `RERANK_PROVIDER=dashscope` 已配置，填密钥后可用 |
| OCR 文档解析 | OCR Provider 凭据 | 需配置 OCR 服务凭据（当前无对应配置项实现） |
| 评测 Judge | 评测模型凭据 | 需配置用于答案质量评估的模型凭据 |

## 6. 最终结论

- **PARTIAL**：可无需凭据验证的链路（Embedding、检索、Agent 证据/引用、SSE）已做真实验证并 PASS。
- **BLOCKED**：LLM、云端 Embedding、Rerank、OCR、评测 Judge 因无有效凭据，显式记为 BLOCKED，未计入 PASS，未用 Mock 冒充。
- 在真实模型凭据补齐并复测前，**不得将项目标记为生产就绪**。
