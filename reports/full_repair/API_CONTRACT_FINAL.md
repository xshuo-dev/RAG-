# API 契约最终矩阵

- 状态：**PASS**
- 依据：后端 OpenAPI（运行实例 `http://localhost:8000/openapi.json`）+ 前端 `src/api/*.js` 静态调用扫描
- 分支：`feat/v2-full-product-repair`

## 概览

| 指标 | 数值 |
| --- | --- |
| 后端路由总数 | 85 |
| 前端静态 API 调用 | 76 |
| 前端调用与后端路由匹配 | 76 / 76 |
| **匹配率** | **100%** |
| 未匹配前端调用 | 0 |

前端 API Client `baseURL=/api`，与后端路由前缀一致。

## 匹配方法

对前端 `src/api/*.js` 中所有 `request.get/post/put/delete(...)` 的静态路径与后端 OpenAPI `paths` 做归一化匹配（参数段统一为占位符），结果 76/76 全部命中，无“前端调用后端不存在接口”的情况。

## 后端路由清单（85）

### 认证 / 用户
- `POST /api/auth/register`、`POST /api/auth/login`、`GET /api/auth/check-username`、`GET /api/auth/me`、`PUT /api/auth/password`、`GET /api/auth/users`

### 知识库 / 分块 / 文档
- `GET/POST /api/knowledge-bases`；`GET/PUT/DELETE /api/knowledge-bases/{kb_id}`；`GET /api/knowledge-bases/{kb_id}/stats|documents|index-status`
- `GET /api/chunks`、`GET /api/chunks/{chunk_id}`、`GET /api/chunks/{chunk_id}/metadata`
- `GET/POST /api/documents`；`DELETE /api/documents/{doc_id}`；`GET /api/documents/{doc_id}/processing|detail|versions`；`POST /api/documents/{doc_id}/reindex|retry-parse|versions`；`POST /api/documents/{doc_id}/versions/{version_id}/publish`；`POST /api/documents/analyze`；`GET /api/documents/capabilities`

### 检索 / 问答 / Agent
- `POST /api/retrieval/search`、`POST /api/chat`、`POST /api/agent/answer`
- `GET/DELETE /api/conversations`、`GET /api/conversations/{conv_id}/messages`

### 评估
- `GET/POST /api/evaluation/datasets`；`GET/PUT/DELETE /api/evaluation/datasets/{dataset_id}`；`GET/POST /api/evaluation/datasets/{dataset_id}/samples`；`POST /api/evaluation/datasets/{dataset_id}/samples/import`；`DELETE /api/evaluation/datasets/{dataset_id}/samples/{sample_id}`
- `GET/POST /api/evaluation/tasks`；`POST /api/evaluation/tasks/{task_id}/start|cancel`；`GET /api/evaluation/tasks/{task_id}|results|samples/{case_id}`；`DELETE /api/evaluation/tasks/{task_id}`
- `GET /api/evaluation/metrics/catalog`

### 模型 / 配置 / 备份
- `GET /api/models/providers`、`GET /api/models/providers/{provider_type}`、`GET /api/models/catalog`、`POST /api/models/providers/probe`、`POST /api/models/providers/switch`
- `GET /api/settings`、`GET /api/settings/retrieval|chunk|model|graph|server|security|user`、`PUT /api/settings/user`、`POST /api/settings/user/reset`、`PUT /api/settings/{group}`、`POST /api/settings/{group}/reset`
- `POST/GET /api/backups`、`GET /api/backups/{backup_id}`、`POST /api/backups/{backup_id}/verify|restore-precheck|restore`、`GET /api/backups/{backup_id}/download`、`DELETE /api/backups/{backup_id}`

### 观测 / 统计
- `GET /api/stats`、`GET /api/metrics`、`GET /api/traces`、`GET /api/traces/{trace_id}`、`GET /api/audit/events`、`GET /api/health`、`GET /metrics`

## 统一约定

- **错误结构**：`code` / `message` / `details` / `trace_id`（SSE error 另含 `category`、`status`）。
- **分页结构**：`total` / `page` / `page_size` / `items`。
- **时间格式**：`YYYY-MM-DD HH:MM` 或 ISO 字符串。
- **权限**：认证接口公开，其余需 Bearer Token，管理接口需 admin。
- **Schema / Service / Router 分层**：接口具备 Pydantic Schema、Service 层业务逻辑、Router 权限检查。

## 结论

前端调用与后端路由 100% 匹配，无幽灵调用，错误结构与权限策略统一。**PASS**。
