# P13 真实 Provider 能力结果

- 时间：2026-12-01
- 分支：`feat/v2-real-ai-e2e`
- 状态：BLOCKED（LLM / Rerank / Judge）/ PASS（Embedding 本地降级）

## 一、能力矩阵（真实记录各 Provider）

| 能力 | Provider | 模型 | 维度 | 真实调用结果 | 结论 |
| --- | --- | --- | --- | --- | --- |
| LLM | dashscope | qwen-plus | — | HTTP 401 invalid_api_key，`answer=""`，`stop_reason=answer_provider_error` | **BLOCKED** |
| Embedding | local_hash | text-embedding-v4（配置） | 1024 | 确定性哈希嵌入，非语义模型 | PASS（本地降级，明确标注） |
| Rerank | dashscope | gte-rerank-v2 | — | HTTP 401，降级 `fallback_lexical` | **BLOCKED**（真实 Rerank）/ PASS（降级链路） |
| Judge | dashscope | qwen-plus | — | 凭据 401，评估 Judge 指标 NOT VERIFIED | **NOT VERIFIED** |
| OCR | dashscope | qwen-plus | — | 文档解析本地完成，OCR 未触发真实云调用 | NOT VERIFIED |

## 二、真实调用证据

- 经 `POST /api/agent/answer`（kb_id=1，真实检索到 6 个来源）触发真实 LLM：
  - `status=FAIL`、`answer_len=0`、`stop_reason=answer_provider_error`。
  - `degraded=true`，warnings：`重排降级：ProviderHTTPError` / `ProviderHTTPError: provider_auth`。
- 检索与图谱扩展真实执行（coverage=1.0），仅 LLM/Rerank 因凭据失败。

## 三、未接通能力声明

- LLM、Rerank、Judge 因 DashScope 凭据无效（401）**未真实接通**，明确标记 BLOCKED / NOT VERIFIED。
- **未使用 Mock 伪造真实 E2E PASS**；失败如实呈现，前端无伪造回答。
- Embedding 的 local_hash 是确定性降级，**明确标注非云端语义模型**，未冒充真实 Embedding。

## 四、解除条件

配置有效 `DASHSCOPE_API_KEY`（见 `P12_CREDENTIAL_AUDIT.md`）后，重跑 agent/answer 与评估任务，LLM/Rerank/Judge 方可真实验证。
