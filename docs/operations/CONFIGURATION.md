# RAG Studio 配置说明

- 模板：`backend/.env.example`
- 本地文件：`backend/.env`（gitignored）
- 状态：**PASS**（模板与校验已实现，真实供应商凭据仍 **BLOCKED**）

## 必需配置

| 变量 | 必需 | 说明 |
|---|---|---|
| `JWT_SECRET` | 是 | 至少 32 位随机值；缺失时应用拒绝启动 |
| `SQLITE_PATH` | 否 | 默认 `./data/app.db`，相对路径以 `backend/` 为基准 |
| `MILVUS_DB_PATH` | 否 | 默认 `./data/milvus.db` |
| `UPLOAD_DIR` | 否 | 默认 `./data/uploads` |
| `DASHSCOPE_API_KEY` | 否 | 缺失时真实 Embedding/LLM/Rerank 为 **BLOCKED** |
| `LLM_BASE_URL` | 否 | 真实 LLM/Embedding 的 OpenAI 兼容基址 |
| `DASHSCOPE_BASE_URL` | 否 | 真实 Rerank 的原生基址 |
| `LOG_JSON` | 否 | 默认 `true`；输出结构化 JSON 日志 |
| `TRACE_STORE_SIZE` | 否 | 内存 trace 上限，默认 `500` |
| `OPENAPI_ENABLED` | 否 | 默认 `false`；关闭 `/docs`、`/redoc`、`/openapi.json` |
| `AUTO_GRANT_DEFAULT_KB` | 否 | 默认 `true`；新用户自动获得默认知识库读权限，多租户部署应设为 `false` |
| `DEEPSEEK_API_KEY` | 否 | `LLM_PROVIDER=deepseek` 时使用；不会复用于 Embedding/Rerank/Judge/OCR |
| `DEEPSEEK_BASE_URL` | 否 | 默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 否 | 默认 `deepseek-chat` |
| `RERANK_CIRCUIT_FAILURE_THRESHOLD` | 否 | Rerank 熔断失败阈值，默认 `3` |
| `RERANK_CIRCUIT_COOLDOWN_SECONDS` | 否 | 熔断冷却秒数，默认 `60` |

## 安全相关默认值

- 生产默认关闭 OpenAPI 文档；仅在受控调试环境将 `OPENAPI_ENABLED` 设为 `true`。
- 健康接口 `/api/health` 仅返回 `status/app/version`，不暴露 environment 或 Provider 详情。
- 注册与改密口令最低 10 位，并拒绝常见弱口令。
- 登录、注册、用户名查重、评估导入/建任务均有限流；超限返回 `429` 与 `Retry-After`。
- 修改口令后，旧 JWT 立即失效（令牌内含口令指纹 `pv`）。
- 普通用户不能修改全局配置、切换 Provider、重置熔断或读取服务器/安全信息。
- 前后端容器均以非 root 用户运行；后端默认仅绑定 `127.0.0.1:8000`。

## 可观测性接口

| 路径 | 权限 | 说明 |
|---|---|---|
| `/api/metrics` | admin | 指标 JSON |
| `/metrics` | admin | Prometheus 文本 |
| `/api/traces` | admin | 最近 trace 摘要 |
| `/api/traces/{trace_id}` | admin | trace/span 详情 |
| `/api/audit/events` | admin | 审计事件查询 |

## Provider 边界

| Provider | 含义 | 证据级别 |
|---|---|---|
| `dashscope` | 真实外部供应商调用 | `EV-R`；无凭据时 **BLOCKED** |
| `local_hash` | 本地确定性向量，仅用于测试/降级 | `EV-S`，不得称为真实 Embedding |
| `lexical` | 本地词法重排，仅用于测试/降级 | `EV-S`，不得称为真实 Rerank 模型 |
| `extractive` | 从检索证据抽取式回答，非生成式 LLM | `EV-S`，不得称为真实 LLM |

## 管理员初始化

- 空库且 `ADMIN_INITIAL_PASSWORD` 为空：生成随机一次性口令到 `backend/data/bootstrap_admin.txt`。
- 空库且配置强口令：直接创建该管理员。
- 已有管理员：不重置密码、不删除用户。
- 显式轮换：`python -m app.cli rotate-admin --generate`。
- 固定弱口令 `123456` 永远不会被新代码创建。

## 启动命令

```powershell
Copy-Item backend\.env.example backend\.env
python -c "import secrets; print(secrets.token_urlsafe(48))"
# 将输出填入 backend\.env 的 JWT_SECRET
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```
