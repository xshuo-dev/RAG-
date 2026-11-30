# R2 — Chat SSE 错误处理修复报告

- 状态：**PASS**
- 提交：`ea71a52` fix(v2): repair chat SSE errors and engineering quality
- 分支：`feat/v2-full-product-repair`

## 修复内容

`/api/chat` 的 SSE error 载荷此前为对象，前端 ChatView 直接拼接显示导致 `[object Object]`。本次统一了错误载荷结构，前端可正确解析对象、字符串与未知结构。

## 错误载荷结构

SSE error 事件统一为：

```json
{
  "type": "error",
  "data": {
    "code": "provider_auth",
    "message": ["模型服务鉴权失败，请检查 API Key 或凭据权限。", "auth"],
    "category": "auth",
    "status": "BLOCKED",
    "trace_id": "..."
  }
}
```

- 保留错误码、错误类别与 `trace_id`，便于定位。
- 不向用户暴露服务端堆栈或密钥。
- 覆盖 401（鉴权）、429（限流）、500、流式中断、解析失败等分类。

## 真实验证

通过项目 Chat 接口发起真实调用（Admin，真实检索链路），捕获真实 SSE 事件：

- `type=sources`：返回真实来源引用，HTTP 200，链路正常。
- `type=trace`：记录真实检索过程，`degraded=true`，`rerank_status=fallback_lexical`。
- `type=error`：DashScope 返回 401，错误事件结构化为 `code=provider_auth`，`category=auth`，`status=BLOCKED`，含 `trace_id`。

前端按分类显示“模型服务鉴权失败”，而非 `[object Object]`，且不伪装为成功回答，用户可重新发起请求。

## 测试

- SSE 正常文本事件、error 对象、error 字符串、未知 payload、401/429/500、流式中断、前端错误渲染均有测试覆盖。
- 后端测试套件 153 项通过。

## 结论

Chat SSE 错误处理修复完成，真实 401 场景正确分类展示。**PASS**。
