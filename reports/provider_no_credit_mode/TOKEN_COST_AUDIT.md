# Token 与成本审计

- 日期：2026-12-01
- 范围：LLM / Agent / Judge / OCR 的 Token 统计、请求计数与成本估算
- 原则：无真实响应不产生 Token；无价格配置显示 `UNKNOWN`，绝不虚构金额

## 1. Token 统计来源

| 调用方 | Token 来源 | 记录位置 |
| --- | --- | --- |
| Chat（SSE） | Provider 流式响应 `usage` | `LLMCallStats` → SSE / Trace / Metrics |
| Agent 回答 | Provider 流式响应 `usage` | `LLMCallStats` → Agent Trace |
| Judge | Provider 流式响应 `usage` | `JudgeResult` / `JudgeCallLog` |
| OCR | 非流式响应 `usage` | `OCRResult` |

DeepSeek 默认不在流式响应中返回 usage，已在 `llm.py` 中对 DeepSeek
显式增加：

```json
{"stream_options": {"include_usage": true}}
```

DashScope 不添加该字段，避免不兼容。

Token 全部来自真实响应；请求失败或未返回 usage 时保持 0，不做估算。

## 2. 请求计数

统一指标：`llm_requests_total`

| 标签 | 含义 |
| --- | --- |
| `result=success` | 真实调用成功 |
| `result=success,degraded=true` | 重试后成功 |
| `result=failure` | 调用失败（附 `code`） |
| `result=blocked` | 凭据缺失或配置阻塞 |
| `source=agent` | Agent 发起的 LLM 调用 |
| `source=judge` | Judge 发起的 LLM 调用 |
| `source=ocr` | OCR 发起的多模态调用 |

Chat 路径原有计数保持不变；本阶段补齐 Agent / Judge / OCR 的调用计数，
使“成功 / 失败 / 阻塞”可在 Observability 页面统一查看。

其他指标：

- `llm_tokens_total{model}`：按模型累计 Token；
- `llm_latency_seconds`：调用延迟直方图；
- `llm_cost_total{model,status}`：成本估算累计。

## 3. 成本估算

新增配置（`backend/.env.example`）：

```dotenv
# 每 1K token 单价；留空表示未知
LLM_PRICE_INPUT_PER_1K=
LLM_PRICE_OUTPUT_PER_1K=
```

计算规则：

```text
cost = prompt_tokens / 1000 * 输入单价
     + completion_tokens / 1000 * 输出单价
```

| 条件 | `cost_status` | `estimated_cost` |
| --- | --- | --- |
| 两个单价均已配置 | `KNOWN` | 计算值 |
| 任一单价为空或非法 | `UNKNOWN` | `None` |

`LLMCallStats`、Agent Trace、Judge 结果均携带 `cost_status`。
Observability 页面在没有任何 `KNOWN` 记录时显示 `UNKNOWN`，
不会显示 0 或猜测金额。

## 4. 当前实际状态

| 项目 | 状态 |
| --- | --- |
| 真实 Token 统计 | **NOT VERIFIED**（无可用额度，未发起真实调用） |
| Token 统计逻辑 | **PASS**（单元测试覆盖 SSE usage 解析） |
| 成本配置 | **PASS**（支持 KNOWN / UNKNOWN） |
| 实际成本金额 | **UNKNOWN**（未配置单价） |
| Provider 调用计数 | **PASS**（Chat / Agent / Judge / OCR 均记录） |

## 5. 测试证据

- `tests/test_deepseek_provider.py::test_stream_chat_parses_sse_and_usage`
- `tests/test_deepseek_provider.py::test_cost_is_unknown_without_price_config`
- `tests/test_deepseek_provider.py::test_cost_is_estimated_from_configured_prices`

结果：全部通过。

## 6. 未做与限制

1. 未配置任何真实价格，因此不显示具体金额；
2. 未进行真实调用，Token 数值与成本金额均保持 `NOT VERIFIED`；
3. 未实现按账单 API 对账，成本仅为单价估算，不代表最终账单。
