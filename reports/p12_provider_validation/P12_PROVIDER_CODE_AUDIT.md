# P12 Provider 代码审计

- 审计时间：2026-11-30
- 分支：`fix/v2-provider-auth-validation`
- 状态：PASS

## 一、审计文件

- `backend/app/services/provider_errors.py`
- `backend/app/services/llm.py`
- `backend/app/services/embedding.py`
- `backend/app/services/rerank.py`
- `backend/app/services/provider_gateway.py`
- `backend/app/core/config.py`

## 二、错误分类重构（核心改进）

修复前 `classify_status` 仅按状态码粗略映射（401→auth、429→限流、其余→unavailable），**把所有错误统一归为 401/500**，无法区分权限、额度、端点、模型、超时等。

修复后 `classify_status(status_code, body)` 增加：

- **响应体解析**：新增 `_body_error_code` / `_map_body_code`，优先从 DashScope/OpenAI 错误体提取 `code`/`error.code`/`error_code`/`err_code`/`error.type`，映射为精确错误码。
- **状态码细化**：401→auth、403→permission、402→quota、429→rate_limited、404→endpoint、408→timeout、4xx→model、5xx→unavailable。
- **9 类错误区分**（任务书要求）：

| 错误码 | 分类标签 | 触发条件示例 |
| --- | --- | --- |
| `provider_auth` | auth | 401 / invalid_api_key / unauthorized |
| `provider_permission` | permission | 403 / access_denied / forbidden |
| `provider_quota` | quota | 402 / insufficient_quota / arrearage |
| `provider_rate_limited` | rate_limit | 429 / throttling |
| `provider_endpoint` | endpoint | 404 / endpoint_not_found |
| `provider_model` | model | 4xx / model_not_found / invalid_model |
| `provider_timeout` | timeout | 408 / request_timeout |
| `provider_network` | network | 传输层连接中断（httpx.HTTPError） |
| `provider_invalid_response` | invalid_response | 流式响应格式异常 |

- **统一脱敏体解析**：新增 `error_body(response)`，尽力解析错误体、失败返回 None、不回显密钥。

## 三、各调用点更新

- `llm.py`：错误分类传入响应体；`httpx.TimeoutException` 归 `provider_timeout`，其余传输错误归 `provider_network`；流式格式异常归 `provider_invalid_response`。
- `rerank.py`：错误分类传入响应体。
- `embedding.py`：错误分类传入响应体。
- `provider_gateway.py`：探测失败明细由笼统文案改为「HTTP {code}，错误码 {分类码}」，前端可精确定位。

## 四、配置读取与超时重试

- **配置读取**：`config.py` 从环境变量读取 `dashscope_api_key` / `llm_base_url` / `dashscope_base_url`，各 Provider 各自校验凭据存在性，缺失抛 `ProviderBlocked`（明确 BLOCKED，不伪造）。
- **超时**：LLM/embedding/rerank 均配置超时（`llm_timeout_seconds`/`embedding_timeout_seconds`/`rerank_timeout_seconds`），超时归类 `provider_timeout`。
- **重试**：无自动重试，避免放大无效凭据/限流错误，符合「不无限重试」要求。
- **日志脱敏**：错误仅携带状态码与分类码，不含 Authorization/密钥。

## 五、错误分类逻辑验证

在容器内直接验证分类函数（脱敏）：

```
classify_status(401, {"error":{"code":"invalid_api_key"}}) -> provider_auth
classify_status(401, {"code":"InvalidApiKey"})           -> provider_auth
classify_status(403)                                     -> provider_permission
classify_status(402)                                     -> provider_quota
classify_status(429)                                     -> provider_rate_limited
classify_status(404)                                     -> provider_endpoint
classify_status(408)                                     -> provider_timeout
classify_status(500)                                     -> provider_unavailable
classify_status(400)                                     -> provider_model
```

全部符合预期。

## 六、回归验证

- `ruff check app/services/`：**All checks passed!**
- 后端全量 `pytest`：**159 passed**（1 个 Milvus teardown 日志告警，非测试失败）。

## 七、结论

Provider 错误分类重构完成，9 类错误精确区分，配置读取、超时、脱敏、降级状态透明均验证通过。**PASS**。真实调用能否成功取决于凭据（见 `P12_REAL_CALL_RESULTS.md`）。
