# Provider 真实调用准备报告（RCF-06）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 结论：**PARTIAL / BLOCKED**（配置与错误分类完成，真实生成能力受额度与 Key 限制）

## 1. 当前 Provider 矩阵

证据：`reports/rc_final/evidence/provider_snapshot.json`。

| 能力 | Provider | 模型 | 配置 | 状态 | 说明 |
| --- | --- | --- | --- | --- | --- |
| LLM | deepseek | `deepseek-chat` | 已配置 | CONFIGURED | 最近 Probe 为 QUOTA_EXHAUSTED |
| Embedding | local_hash | `local_hash` | 本地 | DEGRADED | 确定性哈希，非语义模型 |
| Rerank | dashscope | `gte-rerank-v2` | 未配置 | BLOCKED | `DASHSCOPE_API_KEY` 为空 |
| OCR | dashscope | `qwen-vl-plus` | 未配置 | BLOCKED | `DASHSCOPE_API_KEY` 为空 |
| Judge | dashscope | `qwen-plus` | 未配置 | NOT VERIFIED | 无 Key，Judge 指标不可用 |

## 2. DeepSeek

- Base URL：`https://api.deepseek.com`
- Chat API：`/chat/completions`
- 模型名独立配置：`DEEPSEEK_MODEL=deepseek-chat`
- 流式输出、超时、重试、Token 统计、日志脱敏均已实现。
- 最近真实 Probe（2026-12-01 14:48:12）：
  - HTTP 402
  - `error_code=provider_quota`
  - `error_category=quota`
  - 延迟 595.496 ms
  - `safe_message=账户额度或余额不足，请检查账户额度与计费。`

402 被正确分类为额度不足，未误判为 API Key 无效；未进行重复付费请求。

## 3. DashScope

- Embedding / Rerank / OCR / Judge 均为独立配置项，未复用 DeepSeek Key。
- 无 `DASHSCOPE_API_KEY` 时不发送真实请求，直接返回 BLOCKED。
- Rerank 不可用时，检索使用 `fallback_lexical_provider_blocked`，并在响应中标记 `degraded=true`。

## 4. Probe、熔断与降级

| 检查项 | 结果 | 状态 |
| --- | --- | --- |
| Probe 持久化 | `provider_probe_records` 记录状态、HTTP、延迟、错误分类、request_id | PASS |
| 401/402/403/429/5xx 分类 | 由统一错误目录映射 | PASS |
| 超时处理 | 有超时与重试上限 | PASS |
| Rerank 熔断 | 3 次失败后打开，60s 冷却，半开恢复 | PASS |
| 手动恢复探测 | `POST /api/models/providers/rerank/circuit/reset` | PASS |
| 降级标记 | `degraded` / `rerank_status` / `warnings` 明确返回 | PASS |
| 成功 Probe 的真实外部调用 | 当前无可用额度/Key | BLOCKED |
| 真实 Token usage | 无成功生成响应 | NOT VERIFIED |

### 4.1 本轮修复

审计发现 Agent 的 LLM 分支将 `ProviderHTTPError`（如 402）落入通用异常，标记为 `FAIL`，
与 Chat / Probe 的 `BLOCKED` 语义不一致。已修复为：

- `ProviderBlocked` 与 `ProviderHTTPError` 统一标记 `BLOCKED`，`stop_reason=llm_blocked`。
- 其他未知异常仍标记 `FAIL`，避免把代码缺陷伪装成外部阻塞。
- 新增回归测试 `test_agent_provider_http_error_is_blocked_not_failed`。

## 5. 解除阻塞条件

1. DeepSeek 账户恢复额度，或提供可用的 DashScope Key。
2. 在 `backend/.env` 配置对应 Key（不提交 Git）。
3. 重新执行一次最小真实 Probe 与一次真实生成，记录模型标识、HTTP 状态、延迟、Token usage。
4. Judge 需要额外完成一次真实评分调用。

## 6. 状态

| 项目 | 状态 |
| --- | --- |
| Provider 配置与隔离 | PASS |
| 错误分类 | PASS |
| 降级与熔断 | PASS |
| DeepSeek 真实生成 | BLOCKED（HTTP 402，额度不足） |
| DashScope Embedding/Rerank/OCR | BLOCKED（无 Key） |
| Judge 真实评分 | BLOCKED |
| 真实 Token 统计 | NOT VERIFIED |
