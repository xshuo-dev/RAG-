# R3 — Knowledge Base / Chunk / Document API 报告

- 状态：**PASS**
- 提交：`b3d8f10` feat(v2): add knowledge base, chunk and document processing APIs
- 分支：`feat/v2-full-product-repair`

## 新增接口

路由前缀 `/api/knowledge-bases`、`/api/chunks`、`/api/documents`，共新增 23 个路由。

### Knowledge Base
- `GET/POST /api/knowledge-bases`（列表 / 创建）
- `GET/PUT/DELETE /api/knowledge-bases/{kb_id}`（详情 / 修改 / 删除）
- `GET /api/knowledge-bases/{kb_id}/stats`（统计）
- `GET /api/knowledge-bases/{kb_id}/documents`（知识库文档列表）
- `GET /api/knowledge-bases/{kb_id}/index-status`（索引状态）

### Chunk
- `GET /api/chunks`（列表，支持按 document_id / kb_id 过滤、分页、关键词）
- `GET /api/chunks/{chunk_id}`（详情）
- `GET /api/chunks/{chunk_id}/metadata`（元数据）

### Document 处理
- `GET /api/documents`、`POST /api/documents`（列表 / 上传）
- `GET /api/documents/{doc_id}/processing`（处理状态）
- `GET /api/documents/{doc_id}/detail`（详情与处理日志）
- `POST /api/documents/{doc_id}/retry-parse`（重试解析）
- `POST /api/documents/{doc_id}/reindex`（重试索引）
- `DELETE /api/documents/{doc_id}`（删除）
- 版本：`GET/POST /api/documents/{doc_id}/versions`、`POST .../{version_id}/publish`、`GET /api/documents/capabilities`

## 设计要点

- **权限隔离**：用户只能访问自己被授权的知识库，越权访问返回 4xx 而非 200。
- **删除保护**：知识库下存在文档时拒绝删除（409），避免级联误删。
- **真实数据**：Chunk 数据来自实际索引与数据库，不伪造切块结果。
- **向量不外泄**：向量内容不直接暴露给普通前端用户。
- **路径安全**：上传文件名取 basename 防目录穿越。

## 真实验证

通过 Admin 账号对真实运行服务联调：

- 创建知识库 → 列表 → 详情 → 修改 → 统计 → 索引状态 → 文档列表：全部 2xx，数据一致。
- 上传文档 → 解析（parser_status=parsed）→ 切块（chunk_count=4）→ 索引（index_status=published）→ 状态 ready。
- Chunk 列表按 document_id 过滤返回 4 条，字段含 ordinal/text/doc_id/kb_id。
- Chunk 详情与元数据接口正常，返回 parser/parser_version。

## 缺陷修复

联调中发现删除知识库触发 SQLite 外键约束失败（500）。根因：`delete_kb` 删除成员后未按依赖顺序 flush。已修复（提交 `cf1d79e`），并补充回归测试，测试引擎对齐生产启用 `PRAGMA foreign_keys=ON`。

## 测试

`tests/test_kb_chunk_api.py` 覆盖知识库 CRUD、重复名、删除保护、删除空库、成员隔离、分块查询等，共 10 项通过。

## 结论

知识库 / 分块 / 文档处理 API 完整可用，真实联调通过。**PASS**。
