# P12 真实调用验证结果

- 验证时间：2026-11-30
- 分支：`fix/v2-provider-auth-validation`
- 状态：BLOCKED（LLM / Rerank）；PASS（错误分类与降级链路）

## 一、验证策略

严格按任务书顺序：先检查配置（不请求）→ 核对端点/模型 → 一次最小真实 LLM 调用 → 成功后再真实 Rerank。**不做无限重试、不做批量调用、不伪造成功。**

## 二、真实调用结果

| 能力 | Provider / 端点 | 模型 | HTTP | 真实错误体（脱敏） | 结论 |
| --- | --- | --- | --- | --- | --- |
| LLM | dashscope / compatible-mode/v1/chat/completions | qwen-plus | **401** | `code=invalid_api_key`，"Incorrect API key provided" | **BLOCKED** |
| Rerank | dashscope / api/v1/services/rerank/text-rerank | gte-rerank-v2 | **401** | `code=InvalidApiKey`，"Invalid API-key provided." | **BLOCKED** |
| Embedding | local_hash（未切云） | — | 本地 | 确定性哈希，非云端 | PASS（本地确定性，非语义模型） |

- 调用来源：运行中后端容器真实环境变量注入（Key 长度 35，端点正确），经项目 `probe` 接口与原始 `curl` 双重确认。
- 根因：DashScope 服务端判定 Key 无效。**外部凭据问题，非代码缺陷。**

## 三、接口层错误分类验证（代码已修复并部署）

重建后端镜像、重启容器后，通过项目接口验证错误分类已正确传递（脱敏）：

- `POST /api/models/providers/probe`（llm）：`{"state":"FAIL","configured":true,"detail":"HTTP 401，错误码 provider_auth"}`
- `POST /api/models/providers/probe`（rerank）：`{"state":"FAIL","configured":true,"detail":"HTTP 401，错误码 provider_auth"}`

修复前 detail 为笼统「鉴权或限流失败」，修复后精确到错误码 `provider_auth`，**错误分类 PASS**。

## 四、降级链路透明性验证（真实请求）

经 `POST /api/agent/answer` 发起真实请求（kb_id=1），验证降级状态真实、不伪造：

- 检索、图谱扩展真实执行（`returned=6`，`coverage=1.0`）。
- Rerank 真实降级：`degraded=true`，warning `重排降级：ProviderHTTPError` / `ProviderHTTPError: provider_auth`。
- LLM 真实失败：`status=FAIL`，`answer=""`，`stop_reason=answer_provider_error`，未返回任何伪造回答。

**降级状态透明 PASS**：真实失败如实呈现，未用 Mock 冒充成功。

## 五、耗时与 Token

- 真实 LLM/Rerank 调用均未成功，故**无真实 Token 与模型延迟**，不虚构。
- 接口响应耗时来自本地处理与服务端 401 返回，非模型生成耗时。

## 六、解除 BLOCKED 条件

配置有效 `DASHSCOPE_API_KEY`（见 `P12_CREDENTIAL_AUDIT.md` 操作步骤）后重跑 `probe`：

- LLM `state=PASS` 且 `detail=真实调用成功` → LLM PASS。
- Rerank `state=PASS` → Rerank PASS。

本阶段不假定、不伪造。

## 七、结论

真实 LLM / Rerank 调用 **BLOCKED**（凭据无效）；错误分类重构、接口传递、降级透明 **PASS**。
