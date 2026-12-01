# P13 Agent Trace 结果

- 时间：2026-12-01
- 分支：`feat/v2-real-ai-e2e`
- 状态：PASS（Trace 真实性）

## 一、验证项

对真实 `POST /api/agent/answer` 请求产生的 Trace 逐项核查真实性。

## 二、Trace 概览

- 真实请求产生唯一 Trace ID：`9604239abea349dcc5f57a5da1f20758`。
- `span_count=6`，每条 Span 记录开始/结束时间与耗时。

## 三、Span 明细（真实执行）

| Span | 状态 | 耗时 | 说明 |
| --- | --- | --- | --- |
| http.request | OK | — | 真实入口请求 |
| agent.scope.resolve | OK | 0.6ms | 真实解析检索范围 |
| agent.tool.retrieve | OK | 145.9ms | 真实检索工具调用 |
| agent.tool.graph_expand | OK | 2.0ms | 真实图谱扩展 |
| agent.llm.answer | **ERROR** | 160.5ms | 真实 LLM 调用，401 |
| agent.run | OK | — | 真实编排总耗时 |

## 四、真实性核验

- **Planner / Retrieval / Tool Call 真实发生**：scope.resolve、retrieve、graph_expand 均有真实 span，耗时真实测量。
- **LLM 真实调用记录**：`agent.llm.answer` 真实调用 DashScope，因凭据无效返回 `status=ERROR`、`error=ProviderHTTPError: provider_auth`，**如实记录，未伪造成功、未虚构 Token**。
- **Token**：LLM 未成功，无 Token 数据，未编造。
- **延迟真实**：各 span 耗时为真实测量。
- **失败请求保留 Trace**：LLM 失败仍完整保留全部 span，可定位。
- **无固定模板 / 硬编码步骤 / 虚构**：Trace 由真实请求动态生成。

## 五、脱敏

Trace 中无 API Key、无用户敏感内容，错误仅携带分类码。

## 六、结论

Agent Trace 由真实请求生成，各阶段真实执行，失败如实记录，无伪造。**PASS**（真实 LLM 生成能力 BLOCKED，但 Trace 真实性本身通过）。
