# Agent Trace 真实性验收报告（V5）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：发起真实 Agent 请求，读取真实落库 Trace 记录
- 证据：`evidence/agent_trace_detail.json`、`evidence/agent_trace.txt`、`evidence/traces_list.json`、`evidence/trace_detail.json`

## 一、真实请求生成

通过 `POST /api/agent/answer` 发起一次真实 Agent 问答请求，Trace 由真实请求产生并落库：

- `trace_id=c0b6064933eb6af0a58e551e6c049c1f`
- `request_id=req_dfe7077a677704ce`
- 总耗时 `duration_ms=372.353`，`span_count=6`

Trace 列表接口 `GET /api/traces` 返回真实历史记录（`traces_list.json` 含多条真实 trace），非固定模板。**PASS**。

## 二、Span 逐项核查（真实执行）

| Span | 真实执行 | 关键属性 | 状态 | 结论 |
| --- | --- | --- | --- | --- |
| `http.request` | 是 | `POST /api/agent/answer` status_code=200 | OK | PASS |
| `agent.scope.resolve` | 是 | `kb_ids=[1]`，真实解析检索范围 | OK | PASS |
| `agent.tool.retrieve` | 是 | `tool=knowledge_search`，`query=七天无理由退货`，耗时 210ms | OK | PASS |
| `agent.tool.graph_expand` | 是 | `tool=graph_expand`，`seeds=15`，耗时 7ms | OK | PASS |
| `agent.llm.answer` | 是（真实调用） | `provider=dashscope`，耗时 149ms | **ERROR** | PASS（如实记录错误） |
| `agent.run` | 是 | `scope_hash=087d…`，总耗时 367ms | OK | PASS |

- **Planner / 检索 / Tool Call 真实发生**：`agent.scope.resolve`、`agent.tool.retrieve`、`agent.tool.graph_expand` 均有真实执行记录，属性（query、seeds、tool）来自实际请求，非硬编码步骤。
- **LLM 真实调用记录**：`agent.llm.answer` 真实调用 DashScope，因凭据问题返回 `status=ERROR`，`error="ProviderHTTPError: provider_auth"`。该错误为真实 401 鉴权失败，如实记录，**未伪造成功、未虚构 Token**。

## 三、Token / 延迟 / 错误真实性

- **Token**：LLM span 未产生成功响应，因此**无 Token 数据**，未虚构 Token。检索类 span 无 Token 字段，符合实际。
- **延迟真实测量**：各 span 的 `duration_ms` 为真实测量（如 retrieve 210.066ms、llm 149.085ms、总 372.353ms），非虚构。
- **错误与降级真实记录**：LLM span 的 `status=ERROR` 与 `error=ProviderHTTPError: provider_auth` 为真实错误；检索降级（`local_hash` 嵌入）在检索结果中如实标注，Trace 中未虚构。

## 四、伪造检查

逐项排查是否存在伪造：

- 固定 Trace 模板：**未发现**，Trace 由真实请求动态生成。
- 硬编码执行步骤：**未发现**，span 属性来自实际执行。
- 虚构 Token：**未发现**，LLM 失败无 Token，未编造。
- 虚构延迟：**未发现**，耗时为真实测量。
- 虚构模型回答：**未发现**，LLM 失败如实记录为 ERROR，前端未显示伪造回答。

未真实发生的步骤（LLM 成功回答）明确显示为未成功（ERROR），未冒充。

## 五、DashScope 401 状态

LLM Provider 真实调用返回 401，`agent.llm.answer` span 如实记录 `status=ERROR / ProviderHTTPError: provider_auth`。该 401 状态**保持 BLOCKED**，未修改、未掩盖、未标记为 PASS。

## 六、结论

Agent Trace 由真实请求生成，Planner、检索、Tool Call、LLM 调用、延迟均为真实测量与真实记录，LLM 401 错误如实呈现，无任何伪造。**PASS**（真实 LLM 生成能力因 401 为 **BLOCKED**，但 Trace 真实性本身通过）。
