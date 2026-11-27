# P7 — Observability 阶段验收报告

- 报告日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 上游阶段：P6 `425432b`（证据提交）
- 本阶段提交：见 `git log --oneline --grep "feat(p7)"`
- 阶段状态：**PASS（本地可观测基础）/ PARTIAL（持久化与多实例）**

## 1. 阶段目标

在 P4 Agent 开发之前建立可关联、可度量、可审计的观测基础：

1. 结构化 JSON 日志。
2. `request_id` / `trace_id` / `span_id` 全链路关联。
3. HTTP、检索、缓存、LLM、文档处理指标。
4. 内存 trace store 与 span 记录。
5. 持久化审计事件（SQLite）。
6. 管理员查询接口。
7. 迁移可升级、可降级、可回滚。

## 2. 实施内容

| 模块 | 文件 | 说明 |
|---|---|---|
| 上下文 | `backend/app/observability/context.py` | ContextVar 保存 request/trace/span/user |
| 日志 | `backend/app/observability/logs.py` | JSON Formatter、启动配置、Alembic 重置后恢复 |
| 中间件 | `backend/app/observability/middleware.py` | 请求关联、访问日志、HTTP 指标、root span |
| 指标 | `backend/app/observability/metrics.py` | Counter/Histogram、JSON/Prometheus 输出 |
| 追踪 | `backend/app/observability/tracing.py` | Span、Trace、有界内存 TraceStore |
| 审计 | `backend/app/observability/audit.py` | 最佳努力持久化，失败不影响业务 |
| 审计模型 | `backend/app/models/audit.py` | `audit_events` 表 |
| 迁移 | `backend/migrations/versions/0003_observability.py` | 创建审计表与索引 |
| API | `backend/app/api/observability.py` | metrics/traces/audit 查询 |
| 业务埋点 | `auth.py`、`documents.py`、`chat.py`、`retrieval.py` | 登录、上传、检索、缓存、LLM、发布、删除 |

### 2.1 接口

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/metrics` | admin | 指标 JSON |
| GET | `/metrics` | admin | Prometheus 文本 |
| GET | `/api/traces` | admin | 最近 trace 摘要 |
| GET | `/api/traces/{trace_id}` | admin | trace 与 span 详情 |
| GET | `/api/audit/events` | admin | 审计事件分页/过滤 |

### 2.2 关联字段

- 每个 HTTP 响应返回 `X-Request-ID`、`X-Trace-ID`。
- 客户端可传入合法 `X-Request-ID` / `X-Trace-ID`；非法值自动替换。
- 日志固定字段：`timestamp`、`level`、`logger`、`message`、`request_id`、`trace_id`、`span_id`、`user_id`。
- 访问日志字段：`method`、`path`、`status_code`、`duration_ms`、`client_ip`、`route`。

### 2.3 指标

| 指标 | 类型 | 说明 |
|---|---|---|
| `http_requests_total` | Counter | method/route/status |
| `http_request_duration_seconds` | Histogram | HTTP 延迟 |
| `auth_logins_total` | Counter | success/failure |
| `auth_registrations_total` | Counter | 注册 |
| `chat_requests_total` | Counter | 问答请求 |
| `chat_cached_total` | Counter | scoped cache 命中 |
| `chat_no_evidence_total` | Counter | 无证据拒答 |
| `cache_lookup_total` | Counter | hit/miss |
| `cache_lookup_duration_seconds` | Histogram | 缓存查询延迟 |
| `retrieval_requests_total` | Counter | success/failure/blocked |
| `retrieval_duration_seconds` | Histogram | 检索延迟 |
| `retrieval_sources_total` | Counter | 返回来源数 |
| `retrieval_degraded_total` | Counter | 降级次数 |
| `retrieval_scope_denied_total` | Counter | 越权拒绝 |
| `llm_requests_total` | Counter | success/failure/blocked |
| `embedding_requests_total` | Counter | success/failure/blocked |
| `document_uploads_total` | Counter | 上传结果 |
| `document_version_uploads_total` | Counter | 版本上传 |
| `document_publishes_total` | Counter | 发布 |
| `document_reindex_total` | Counter | 重建索引 |
| `document_deletes_total` | Counter | 删除 |

## 3. 真实本地验证

### 3.1 迁移

先在副本上验证：

```text
upgrade 0002 -> 0003          PASS
downgrade 0003 -> 0002        PASS
upgrade 0002 -> 0003          PASS
audit_events table + 5 indexes PASS
```

随后对真实 `backend/data/app.db` 执行：

```text
version = 0003_observability
audit_events = 存在
```

迁移前备份：

```text
E:\RAG-Studio-Backups\20261127-pre-p7\app.db
E:\RAG-Studio-Backups\20261127-pre-p7\migration-test\app.db
```

状态：**PASS**。

### 3.2 请求关联

真实请求：

```text
GET /api/health
X-Request-ID: req_p7_probe_0001
X-Trace-ID: 11111111111111111111111111111111
```

响应：

```text
200, X-Request-ID=req_p7_probe_0001, X-Trace-ID=111...111
```

状态：**PASS**。

### 3.3 结构化日志

真实运行日志（节选）：

```json
{
  "timestamp": "2026-11-27T14:58:48.624+00:00",
  "level": "INFO",
  "logger": "rag.http",
  "message": "request completed",
  "request_id": "req_p7_logcheck2",
  "trace_id": "c39947c987d748759075e956e7fca356",
  "span_id": "ccf4d8397fac6de9",
  "user_id": null,
  "event": "http.request",
  "method": "GET",
  "path": "/api/health",
  "status_code": 200,
  "duration_ms": 23.729
}
```

状态：**PASS**。

> 验证中发现并修复：Alembic `fileConfig` 在启动时重置 root logger 并禁用已有 logger，
> 导致请求日志被吞。已改为 `disable_existing_loggers=False`，并在迁移后强制重配 JSON 日志。

### 3.4 指标与 Trace

真实检索请求 `POST /api/retrieval/search`：

```text
200, sources=2, degraded=true
trace spans:
  http.request          OK  761.33 ms
  rag.scope.resolve     OK    7.15 ms
  rag.retrieval         OK  738.77 ms
```

指标：

```text
http_requests_total{method=POST, route=/api/retrieval/search, status=200} = 1
retrieval_duration_seconds{endpoint=search} count=1 sum=0.740901
auth_logins_total{result=success} = 1
```

Prometheus 端点输出 47 行，包含 `_bucket` / `_count` / `_sum`。

状态：**PASS**。

### 3.5 审计

真实事件：

| action | result | actor_id | request_id |
|---|---|---|---|
| `auth.login` | success | 1 | 实测关联 |
| `auth.login` | failure | null | 实测关联 |

错误密码真实返回 401，并持久化失败审计。

状态：**PASS**。

## 4. 自动化验证

| 项目 | 命令 | 结果 | 状态 |
|---|---|---|---|
| Ruff | `..\.venv\Scripts\python.exe -m ruff check app tests` | All checks passed | **PASS** |
| 后端测试 | `..\.venv\Scripts\python.exe -m pytest -q` | 82 passed | **PASS** |
| 前端 Lint/Test/Build | P3 相同命令 | 通过 | **PASS** |

新增测试覆盖：

- request ID / trace ID 透传与非法值替换。
- JSON 日志字段。
- Counter/Histogram JSON 与 Prometheus 输出。
- Span 记录与 TraceStore。
- 审计事件持久化。
- `/api/metrics` 鉴权与 Prometheus 输出。

## 5. 限制与未完成项

| 项目 | 状态 | 说明 |
|---|---|---|
| Trace 持久化 | **PARTIAL** | 当前为有界内存，重启丢失；P8/P10 可接 OTLP/Tempo |
| 多进程指标聚合 | **PARTIAL** | 进程内指标；多 worker 需 Prometheus 聚合 |
| Dashboard | **NOT VERIFIED** | P9 前端观测页 |
| 告警 | **NOT VERIFIED** | P8/P10 |
| 成本/token 观测 | **BLOCKED** | 无真实 LLM 凭据，无法采集真实 usage |
| SSE 流式完成耗时 | **PARTIAL** | HTTP 中间件统计到响应建立；内部 span 统计检索/LLM 阶段 |
| 审计写入延迟 | **PARTIAL** | 同步 SQLite 提交；P8 压测评估 |
| 日志脱敏完整审计 | **PARTIAL** | 已避免记录密码/Key，仍需 P8 全面审查 |

## 6. 回滚方案

```powershell
Set-Location E:\RAG-Studio\backend
..\.venv\Scripts\python.exe -c "from alembic import command; from app.core.config import BASE_DIR; from app.core.migrations import prepare_config; command.downgrade(prepare_config(BASE_DIR), '0002_v2_knowledge')"
```

- 迁移仅新增 `audit_events`，不修改现有业务表。
- 代码回滚：`git revert <P7-SHA>`。
- 数据备份：`E:\RAG-Studio-Backups\20261127-pre-p7\app.db`。

## 7. 验收结论

- 结构化日志、请求关联、指标、trace、审计、查询接口：**PASS**。
- 迁移升级/降级/再升级：**PASS**。
- 真实外部模型 token/成本观测：**BLOCKED**。
- 告警、Dashboard、多实例聚合：**NOT VERIFIED**，留待 P8/P9/P10。
