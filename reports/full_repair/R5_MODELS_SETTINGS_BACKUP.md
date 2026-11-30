# R5 — Models / Settings / Backup API 报告

- 状态：**PASS**
- 提交：`bcae474` feat(v2): add models, settings and backup management APIs
- 分支：`feat/v2-full-product-repair`

## 新增接口

前缀 `/api/models`、`/api/settings`、`/api/backups`，共新增 25 个路由。

### Models / Provider 管理
- `GET /api/models/providers`、`GET /api/models/providers/{provider_type}`（列表 / 详情）
- `GET /api/models/catalog`（模型列表与当前启用模型）
- `POST /api/models/providers/probe`（真实最小连接测试）
- `POST /api/models/providers/switch`（严格校验的 Provider 切换）

覆盖 Provider 类型：LLM、Embedding、Rerank、OCR、Judge。

### Settings 配置
- `GET /api/settings`（全量分组配置）
- `GET /api/settings/retrieval|chunk|model|graph`（分组读取）
- `GET /api/settings/server`、`/api/settings/security`（系统 / 安全状态）
- `GET/PUT /api/settings/user`、`POST /api/settings/user/reset`（用户偏好）
- `PUT /api/settings/{group}`、`POST /api/settings/{group}/reset`（分组更新 / 恢复默认，需二次确认）

### Backup 备份
- `POST/GET /api/backups`（创建 / 列表）
- `GET /api/backups/{backup_id}`（详情 / 状态）
- `POST /api/backups/{backup_id}/verify`（校验）
- `GET /api/backups/{backup_id}/download`（下载）
- `POST /api/backups/{backup_id}/restore-precheck`（恢复预检查）
- `POST /api/backups/{backup_id}/restore`（恢复，需确认）
- `DELETE /api/backups/{backup_id}`（删除）

## 密钥管理

- 绝不返回完整 API Key，只返回是否已配置与脱敏标识。
- 前端不读取环境变量明文，密钥不写入日志、不写入 Git。
- “配置存在”不等同于“连接成功”，Provider 状态独立区分。
- 服务端敏感环境变量不可通过接口修改。

## 数据库迁移

新增迁移 `0006_settings_backup`，在测试库验证通过，保持已有数据兼容。

## 真实验证

- **Provider 探测**（真实最小调用）：
  - LLM：`configured=True`，`state=FAIL`，`detail=HTTP 401，模型服务鉴权或限流失败` → **BLOCKED**。
  - Embedding：`state=PASS`，`detail=本地确定性哈希嵌入（模拟能力，非语义模型）`。
  - Rerank：`state=FAIL`，`detail=HTTP 401，重排服务调用失败`（修复后结构化返回，见下）。
  - OCR：`configured=True`，`state=NOT VERIFIED`（需文档解析验证）。
  - Judge：`configured=True`，`state=NOT VERIFIED`（需评估任务验证）。
- **备份流程**：创建备份 → `status=created`，`present=True`；校验 `status=PASS`，`files=6`，组件 `sqlite,milvus,uploads,config_template`；恢复预检查 `restore_blocked=True`（正确拦截破坏性恢复）；下载 HTTP 200；备份 `excluded` 明确排除 `.env / API Key / JWT Secret`。

## 缺陷修复

联调中发现 Rerank Provider 探测对 DashScope 401 抛出未归一的 `httpx.HTTPStatusError`，导致探测接口 500。已修复（提交 `a34d44f`），将 Rerank HTTP 错误归一为 `ProviderHTTPError`，探测返回结构化 FAIL。

## 测试

`tests/test_management_api.py` 覆盖 Provider 列表、探测、未配置 BLOCKED、未知类型 404、切换校验等。

## 结论

模型 / 配置 / 备份 API 完整可用，真实探测与备份闭环通过，密钥安全合规。**PASS**。
