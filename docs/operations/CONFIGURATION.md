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
