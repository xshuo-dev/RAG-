# RAG Studio V2 — 后端 API 审计报告

- 审计时间：2026-11-30
- 后端地址：`http://localhost:8000`（容器 `rag-studio-backend`，healthy）
- OpenAPI 实测路由总数：**28 个操作**（27 个业务 + `/api/health`）
- 审计方式：只读（OpenAPI 枚举 + 真实 HTTP 探测 + 源码核对）

## 一、已实现且实测可用的路由（PASS）

| 方法 | 路由 | 说明 | 实测 |
|---|---|---|---|
| POST | `/api/auth/register` | 注册（重复 409） | PASS |
| GET | `/api/auth/check-username` | 用户名查重 | PASS |
| POST | `/api/auth/login` | 登录签发 JWT | PASS |
| GET | `/api/auth/me` | 当前用户 | PASS |
| PUT | `/api/auth/password` | 修改密码 | PASS |
| GET | `/api/auth/users` | 用户列表（管理员） | PASS |
| POST | `/api/agent/answer` | Agentic 问答 | PARTIAL（LLM 401 阻断，见 §三） |
| GET | `/api/documents/capabilities` | 解析能力 | PASS |
| GET | `/api/documents` | 文档分页列表（管理员） | PASS |
| POST | `/api/documents` | 上传文档+入库 | PASS |
| POST | `/api/documents/analyze` | 解析校验（不入库） | PASS（后端实现，前端未调用） |
| GET | `/api/documents/{id}/versions` | 版本列表 | PASS |
| POST | `/api/documents/{id}/versions` | 上传新版本 | PASS |
| POST | `/api/documents/{id}/versions/{vid}/publish` | 发布版本 | PASS |
| POST | `/api/documents/{id}/reindex` | 重建索引 | PASS |
| DELETE | `/api/documents/{id}` | 删除文档 | PASS |
| GET | `/api/conversations` | 会话列表 | PASS |
| GET | `/api/conversations/{id}/messages` | 会话消息 | PASS |
| DELETE | `/api/conversations/{id}` | 删除会话 | PASS |
| POST | `/api/chat` | SSE 流式问答 | PARTIAL（LLM 401 阻断生成） |
| POST | `/api/retrieval/search` | 混合检索 | PARTIAL（rerank 401 降级） |
| GET | `/api/stats` | 仪表盘统计 | PASS |
| GET | `/api/metrics` | 指标 JSON（管理员） | PASS |
| GET | `/metrics` | Prometheus 文本 | PASS |
| GET | `/api/traces` | 追踪列表 | PASS |
| GET | `/api/traces/{trace_id}` | 追踪详情 | PASS（后端实现，前端未调用） |
| GET | `/api/audit/events` | 审计事件 | PASS |
| GET | `/api/health` | 健康检查 | PASS |

## 二、明确缺失的后端接口（MISSING，实测全部 404）

以下为任务书与 V2 能力清单预期，但后端**无路由**：

| 能力 | 探测路径 | 结果 | 数据/服务层现状 |
|---|---|---|---|
| 知识库 CRUD | `/api/knowledge-bases`、`/api/knowledge_bases`、`/api/kb` | 404 | 有 `knowledge_bases`/`workspaces` 表，无接口 |
| 评估 | `/api/evaluation`、`/api/evaluations` | 404 | 有 `app/evaluation/` 服务，无路由 |
| 模型/Provider 管理 | `/api/models`、`/api/provider` | 404 | 无路由无 schema |
| 设置 | `/api/settings` | 404 | 无路由 |
| 分块查询/预览 | `/api/chunks`、`/api/chunk-explorer` | 404 | 有 `chunks` 表，无接口 |
| 备份/恢复 | `/api/backup` | 404 | 有 BACKUP_RESTORE 文档，无接口 |

**结论：服务层能力（Graph RAG / Evaluation / Knowledge Processing）已实现，但未暴露 HTTP 入口，属于"后端半成品"。**

## 三、真实模型调用现状（BLOCKED）

`/api/health` 配置状态：

| Provider | provider | real_external_configured |
|---|---|---|
| embedding | `local_hash` | false（本地哈希，非真实云端） |
| llm | `dashscope` | true（已配置 Key） |
| rerank | `dashscope` | true（已配置 Key） |

真实调用实测结果（容器日志 httpx 记录）：

- `POST https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions` → **HTTP 401 Unauthorized**
- `POST https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank` → **HTTP 401 Unauthorized**

影响：

- `/api/chat`：检索与 sources 正常，但生成阶段返回 `error / llm_error / FAIL`。
- `/api/agent/answer`：返回 `FAIL / answer_provider_error / degraded=true`。
- `/api/retrieval/search`：检索可用，rerank 降级为 `fallback_lexical`，`degraded=true`。

**该 401 为服务端凭据拒绝，非代码缺陷。按规则记为 BLOCKED，不判 FAIL，不使用 Mock 冒充。**

## 四、接口缺陷（非阻断）

1. **SSE error 载荷与前端不匹配**：`/api/chat` 的 `error` 事件返回对象 `{code, message, status}`，前端直接字符串拼接显示 `[object Object]`。属前后端契约不一致（详见 API_CONTRACT_MATRIX）。
2. **`/api/documents/analyze`、`/api/traces/{id}` 已实现但无前端调用方**：功能存在但未接入 UI。

## 五、结论

- 已实现路由功能正确、权限/限流/审计齐备：**PASS（核心 API 层）**。
- 覆盖率不足，多个 V2 能力无 HTTP 入口：**PARTIAL（整体）**。
- 真实 LLM/Rerank 因凭据被拒不可用：**BLOCKED（外部依赖）**。
- 缺失接口清单明确，是后续修复的重点：**MISSING（KB/Eval/Models/Settings/Chunk/Backup）**。
