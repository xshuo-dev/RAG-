# RAG Studio V2 — 前后端 API 契约矩阵

- 更新时间：2026-11-30（前三批全量修复完成后重新生成）
- 前端 baseURL：`/api`（`frontend/src/api/request.js`），nginx 反代 `/api/` → backend:8000
- 口径：前端 `src/api/*.js` 实际调用的每个请求 ↔ 后端运行实例 OpenAPI 路由逐一比对
- 依据：`http://localhost:8000/openapi.json`（85 路由）+ 前端静态调用扫描（76 调用）

## 一、总数

| 指标 | 数值 |
|---|---|
| 后端 HTTP 操作总数 | 85 |
| 前端 API 客户端静态调用 | 76 |
| 契约匹配（方法+路径一致） | 76 / 76 |
| **契约匹配率** | **100%** |
| 前端调用但后端缺失的路由 | 0 |
| 契约不匹配/缺陷 | 0（`/api/chat` SSE error 载荷已修复） |
| 修复前标记的能力缺失（KB/Eval/Models/Settings/Chunk/Backup） | 6 组，现已全部实现 |

## 二、修复前后对比

| 阶段 | 后端操作数 | 前端调用 | 匹配率 | 能力缺失组 |
|---|---|---|---|---|
| 修复前审计 | 28 | 23 | 低（多组无后端） | 6 组（KB/Eval/Models/Settings/Chunk/Backup） |
| 修复后（当前） | 85 | 76 | 100% | 0 组 |

## 三、按模块契约矩阵

> 下表列出各模块前端调用与后端路由的对应关系，全部方法+路径一致，实测可用。

### 认证（auth.js → /api/auth/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| login | POST `/auth/login` | `/api/auth/login` | PASS |
| register | POST `/auth/register` | `/api/auth/register` | PASS |
| checkUsername | GET `/auth/check-username` | `/api/auth/check-username` | PASS |
| fetchMe | GET `/auth/me` | `/api/auth/me` | PASS |
| changePassword | PUT `/auth/password` | `/api/auth/password` | PASS |
| fetchUsers | GET `/auth/users` | `/api/auth/users` | PASS |

### 知识库（knowledge.js → /api/knowledge-bases/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| listKnowledgeBases | GET `/knowledge-bases` | `/api/knowledge-bases` | PASS |
| createKnowledgeBase | POST `/knowledge-bases` | `/api/knowledge-bases` | PASS |
| getKnowledgeBase | GET `/knowledge-bases/{id}` | 同 | PASS |
| updateKnowledgeBase | PUT `/knowledge-bases/{id}` | 同 | PASS |
| deleteKnowledgeBase | DELETE `/knowledge-bases/{id}` | 同 | PASS（FK 缺陷已修复） |
| getKbStats | GET `/knowledge-bases/{id}/stats` | 同 | PASS |
| getKbDocuments | GET `/knowledge-bases/{id}/documents` | 同 | PASS |
| getKbIndexStatus | GET `/knowledge-bases/{id}/index-status` | 同 | PASS |

### 分块（chunks.js → /api/chunks/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| fetchChunks | GET `/chunks` | `/api/chunks` | PASS |
| fetchChunkDetail | GET `/chunks/{chunkId}` | 同 | PASS |
| fetchChunkMetadata | GET `/chunks/{chunkId}/metadata` | 同 | PASS |

### 文档（documents.js → /api/documents/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| fetchDocuments | GET `/documents` | `/api/documents` | PASS |
| uploadDocument | POST `/documents` | 同 | PASS |
| removeDocument | DELETE `/documents/{id}` | 同 | PASS |
| fetchDocumentVersions | GET `/documents/{id}/versions` | 同 | PASS |
| addDocumentVersion | POST `/documents/{id}/versions` | 同 | PASS |
| publishDocumentVersion | POST `/documents/{id}/versions/{version_id}/publish` | 同 | PASS |
| reindexDocument | POST `/documents/{id}/reindex` | 同 | PASS |
| analyzeDocument | POST `/documents/analyze` | 同 | PASS |
| fetchDocumentProcessing | GET `/documents/{id}/processing` | 同 | PASS |
| fetchDocumentDetail | GET `/documents/{id}/detail` | 同 | PASS |
| retryParseDocument | POST `/documents/{id}/retry-parse` | 同 | PASS |

### 检索 / 问答 / 会话

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| searchRetrieval | POST `/retrieval/search` | `/api/retrieval/search` | PASS |
| streamChat | POST `/chat` | `/api/chat` | PASS（LLM 401 见 BLOCKED） |
| askAgent | POST `/agent/answer` | `/api/agent/answer` | PASS |
| listConversations | GET `/conversations` | `/api/conversations` | PASS |
| deleteConversation | DELETE `/conversations/{id}` | 同 | PASS |
| fetchConversationMessages | GET `/conversations/{id}/messages` | 同 | PASS |

### 评估（evaluation.js → /api/evaluation/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| fetchDatasets / createDataset / getDataset / updateDataset / deleteDataset | GET/POST/PUT/DELETE `/evaluation/datasets[/{id}]` | 同 | PASS |
| fetchSamples / addSample / importSamples / deleteSample | `/evaluation/datasets/{id}/samples[/{sampleId}]` | 同 | PASS |
| fetchTasks / createTask / getTask / deleteTask | `/evaluation/tasks[/{taskId}]` | 同 | PASS |
| startTask / cancelTask | POST `/evaluation/tasks/{taskId}/start|cancel` | 同 | PASS |
| fetchTaskResults | GET `/evaluation/tasks/{taskId}/results` | 同 | PASS |
| fetchMetricCatalog | GET `/evaluation/metrics/catalog` | 同 | PASS |

### 模型（models.js → /api/models/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| listProviders | GET `/models/providers` | `/api/models/providers` | PASS |
| getProvider | GET `/models/providers/{type}` | 同 | PASS |
| getModelCatalog | GET `/models/catalog` | `/api/models/catalog` | PASS |
| probeProvider | POST `/models/providers/probe` | 同 | PASS |
| switchProvider | POST `/models/providers/switch` | 同 | PASS |

### 配置（settings.js → /api/settings/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| getAllSettings | GET `/settings` | `/api/settings` | PASS |
| getServerInfo / getSecurityInfo | GET `/settings/server|security` | 同 | PASS |
| getGroupSettings | GET `/settings/{group}` | 同 | PASS |
| updateGroupSettings | PUT `/settings/{group}` | 同 | PASS |
| resetGroupSettings | POST `/settings/{group}/reset` | 同 | PASS |
| getUserSettings / updateUserSettings / resetUserSettings | `/settings/user` | 同 | PASS |

### 备份（backup.js → /api/backups/*）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| listBackups / createBackup | GET/POST `/backups` | `/api/backups` | PASS |
| getBackup | GET `/backups/{id}` | 同 | PASS |
| verifyBackup | POST `/backups/{id}/verify` | 同 | PASS |
| downloadBackup | GET `/backups/{id}/download` | 同 | PASS |
| restorePrecheck | POST `/backups/{id}/restore-precheck` | 同 | PASS |
| restoreBackup | POST `/backups/{id}/restore` | 同 | PASS |
| deleteBackup | DELETE `/backups/{id}` | 同 | PASS |

### 观测 / 统计（observability.js / stats.js）

| 前端函数 | 方法+路径 | 后端路由 | 结论 |
|---|---|---|---|
| fetchStats | GET `/stats` | `/api/stats` | PASS |
| fetchMetrics | GET `/metrics` | `/api/metrics` | PASS |
| fetchTraces | GET `/traces` | `/api/traces` | PASS |
| getTrace | GET `/traces/{trace_id}` | 同 | PASS |
| fetchAuditEvents | GET `/audit/events` | `/api/audit/events` | PASS |

## 四、统一约定

- **错误结构**：`code` / `message` / `details` / `trace_id`；SSE error 另含 `category` / `status`。
- **分页结构**：`total` / `page` / `page_size` / `items`。
- **时间格式**：`YYYY-MM-DD HH:MM` 或 ISO。
- **权限**：认证公开，其余需 Bearer Token，管理接口需 admin 角色。
- **分层**：Pydantic Schema + Service 层 + Router 权限校验。

## 五、结论

前端 76 个静态调用与后端 85 个路由全部匹配（100%），无“前端调用后端不存在”的情况；统一错误结构、分页、权限策略一致。修复前标记的 6 组能力缺失已全部补齐。**PASS**。
