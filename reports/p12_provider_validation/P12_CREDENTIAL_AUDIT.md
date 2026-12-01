# P12 凭据配置审计

- 审计时间：2026-11-30
- 分支：`fix/v2-provider-auth-validation`
- 状态：PASS（配置读取/脱敏）/ BLOCKED（真实调用）

## 一、审计范围与方法

只读检查本地配置，不打印、不输出、不提交任何密钥内容。仅记录存在性与长度等非敏感信息。

## 二、配置核对

| 项 | 实际值 | 结论 |
| --- | --- | --- |
| `backend/.env` 存在 | 是 | PASS |
| `.env` 被 gitignore 排除 | 是（`git check-ignore backend/.env` 命中） | PASS |
| `DASHSCOPE_API_KEY` | 存在，长度 35（内容不输出） | PASS |
| `LLM_BASE_URL` | `https://dashscope.aliyuncs.com/compatible-mode/v1`（OpenAI 兼容端点） | PASS |
| `DASHSCOPE_BASE_URL` | `https://dashscope.aliyuncs.com/api/v1`（原生端点，供 Rerank） | PASS |
| `LLM_PROVIDER` | `dashscope` | PASS |
| `RERANK_PROVIDER` | `dashscope` | PASS |
| `EMBEDDING_PROVIDER` | `local_hash` | PASS |
| `LLM_MODEL` | `qwen-plus` | PASS |
| `RERANK_MODEL` | `gte-rerank-v2` | PASS |
| Docker env_file 注入 | `docker-compose.yml` 通过 `env_file: backend/.env` 注入，容器内 Key 长度 35 | PASS |
| 环境变量覆盖 | 无额外覆盖变量 | PASS |

## 三、真实调用根因诊断（脱敏）

在运行容器内对 LLM 与 Rerank 端点各发起一次最小真实调用，捕获真实错误体：

- **LLM（compatible-mode/chat/completions）**：HTTP **401**，错误体 `{"error":{"code":"invalid_api_key","type":"invalid_request_error","message":"Incorrect API key provided..."}}`。
- **Rerank（api/v1/services/rerank/text-rerank）**：HTTP **401**，错误体 `{"code":"InvalidApiKey","message":"Invalid API-key provided."}`。

**根因结论**：DashScope 服务端明确判定当前 `DASHSCOPE_API_KEY` **无效（invalid_api_key / InvalidApiKey）**。这是**外部凭据问题**，不是代码缺陷。可能原因：Key 已失效/被吊销、Key 类型与当前账户/区域不匹配、复制时混入空白或换行、账户未开通对应模型权限。

## 四、需用户执行的操作（解除 BLOCKED）

1. 登录 DashScope（阿里云百炼）控制台，进入「API-KEY 管理」。
2. 确认存在一个**有效**的 API Key，且账户状态正常、未欠费、已开通 `qwen-plus` 与 `gte-rerank-v2` 使用权限。
3. 核对 Key 区域（如为国际站/新加坡区域，Base URL 需对应），避免区域不匹配。
4. 用新 Key 替换 `backend/.env` 中的 `DASHSCOPE_API_KEY`，保持 `LLM_BASE_URL` / `DASHSCOPE_BASE_URL` 不变。
5. 重启后端容器使新 Key 生效，再执行 `POST /api/models/providers/probe` 验证。

本阶段不擅自替换用户生产 Key、不猜测、不伪造。

## 五、脱敏与安全

- 全程未输出密钥内容，仅记录长度（35）。
- 错误体仅保留错误码与消息，未含密钥。
- `.env` 未进入 Git，`git diff` 无密钥。

## 六、结论

配置读取正确、脱敏合规 **PASS**；真实 LLM / Rerank 调用因凭据无效 **BLOCKED**（外部条件，非代码问题）。
