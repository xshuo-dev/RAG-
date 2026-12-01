# DeepSeek Provider 状态报告

- 日期：2026-12-01
- 分支：`fix/v2-provider-no-credit-mode`
- 真实调用结论：**BLOCKED**（DeepSeek 账户额度已耗尽，用户暂不充值）
- 本阶段是否产生付费调用：**否**

## 1. 实现范围

| 能力 | 实现 | 状态 |
| --- | --- | --- |
| Provider 名称 | `LLM_PROVIDER=deepseek` | PASS |
| Base URL | `https://api.deepseek.com` | PASS |
| Chat API | `POST /chat/completions` | PASS |
| 模型独立配置 | `DEEPSEEK_MODEL`，默认 `deepseek-chat` | PASS |
| 模型名隔离 | 拒绝 `qwen*` / `text-embedding*` / `gte-*` | PASS |
| 流式输出 | SSE `data:` 增量解析 | PASS |
| 超时 | `LLM_TIMEOUT_SECONDS` | PASS |
| 重试 | 仅超时/网络/429/5xx，有限次数 | PASS |
| Token 统计 | 解析 `usage`；DeepSeek 显式开启 `stream_options.include_usage` | PASS |
| 日志脱敏 | `redact_secrets()` 覆盖 `sk-*`、Bearer、`api_key=` | PASS |
| 错误分类 | 401/402/403/429/超时/网络/端点/模型 | PASS |
| 成本估算 | 仅在配置单价时计算，否则 UNKNOWN | PASS |

关键文件：

- `backend/app/services/llm.py`
- `backend/app/services/provider_errors.py`
- `backend/app/services/provider_gateway.py`
- `backend/app/agent/answer.py`
- `backend/app/agent/orchestrator.py`
- `backend/app/api/models.py`
- `backend/.env.example`

## 2. 错误分类规则

| 场景 | 判定 |
| --- | --- |
| HTTP 401 / `invalid_api_key` | `provider_auth` → `AUTH_ERROR` |
| HTTP 402 / `Insufficient Balance` / `余额不足` | `provider_quota` → `QUOTA_EXHAUSTED` |
| HTTP 403 | `provider_permission` → `AUTH_ERROR` |
| HTTP 429 | `provider_rate_limited` → `DEGRADED` |
| 超时 / 连接中断 | `provider_timeout` / `provider_network` → `DEGRADED` |
| 端点不存在 | `provider_endpoint` → `DISABLED` |
| 模型不存在 | `provider_model` → `DISABLED` |

额度判定优先于错误体 code：DeepSeek 余额不足可能返回
`400 + invalid_request_error + Insufficient Balance`，若先解析 code 会被误判为模型错误。
单元测试已覆盖该组合。

## 3. 凭据隔离

- `LLM_PROVIDER=deepseek` 时只读取 `DEEPSEEK_API_KEY`；
- `LLM_PROVIDER=dashscope` 时只读取 `DASHSCOPE_API_KEY`；
- 任一 Provider 缺少自身 Key 时返回 `BLOCKED`，**不会**借用另一 Provider 的 Key；
- Embedding / Rerank / OCR / Judge 固定使用 DashScope，不读取 DeepSeek Key。

对应测试：

- `test_deepseek_never_falls_back_to_dashscope_key`
- `test_dashscope_never_uses_deepseek_key`
- `test_provider_status_blocked_when_only_other_provider_key_exists`

## 4. 测试结果

命令：

```bash
python -m pytest tests/test_deepseek_provider.py tests/test_rerank_circuit.py -q
```

结果：`18 passed`

其中 DeepSeek 专项覆盖：

- Base URL 与模型配置；
- DashScope 模型名拒绝；
- Key 双向隔离；
- 401 → `provider_auth`；
- 402 / `Insufficient Balance` → `provider_quota`；
- SSE 增量与 usage 解析；
- 脱敏；
- 成本 KNOWN / UNKNOWN；
- Agent 自动模式按当前 Provider 凭据选择。

## 5. 真实调用状态

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| DeepSeek 真实 LLM 调用 | **BLOCKED** | 账户额度耗尽，用户明确暂不充值 |
| DeepSeek 流式链路 | **NOT VERIFIED** | 无额度，未发起真实请求 |
| DeepSeek Token 实际返回 | **NOT VERIFIED** | 同上 |
| DeepSeek 错误分类（真实响应） | **PARTIAL** | 分类逻辑由单元测试覆盖；真实 402 响应体未复测 |

本阶段没有为了“验证通过”而发起任何付费请求，也没有使用 Mock 冒充真实调用。

## 6. 启用条件

账户恢复额度后：

1. 在 `backend/.env` 设置 `LLM_PROVIDER=deepseek`；
2. 设置 `DEEPSEEK_API_KEY`（不要写入 `DASHSCOPE_API_KEY`）；
3. 保持 `DEEPSEEK_BASE_URL=https://api.deepseek.com`；
4. 重启后端后，在 Models 页面执行一次 LLM 连接测试；
5. 成功状态应为 `AVAILABLE`，失败按错误码显示 `AUTH_ERROR` / `QUOTA_EXHAUSTED` / `DEGRADED`。

在此之前，真实调用必须保持 **BLOCKED**。
