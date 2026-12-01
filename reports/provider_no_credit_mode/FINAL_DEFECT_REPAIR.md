# RAG Studio V2 — 最后一轮缺陷修复与在线验收报告

- 项目目录：`E:\RAG-Studio`
- 分支：`fix/v2-provider-no-credit-mode`
- 修复前 HEAD：`befe960`
- 验收时间：2026-12-01 22:27–22:52（Asia/Shanghai）
- 运行地址：前端 `http://localhost:18080/`，后端 `http://localhost:8000/`

## 0. 结论摘要

| 项目 | 结论 | 说明 |
| --- | --- | --- |
| `/admin` 404 | **PASS** | 管理员登录后进入 `/admin`，刷新 200；普通用户被重定向，未登录进入登录页 |
| Probe 结果持久化 | **PASS** | 新表 `provider_probe_records`，刷新页面与后端重启后记录仍存在 |
| Models 按模型展示 | **PASS** | 凭据、最近 Probe、检查时间、HTTP、延迟、需重检状态均来自真实接口 |
| Token 统计口径 | **PASS** | Probe 与模型生成分开计数；无 usage 显示 UNKNOWN，不转成 0 |
| 成本 UNKNOWN 语义 | **PASS** | 未配置单价不写入 0 成本，页面显示 UNKNOWN |
| 数据库迁移 | **PASS** | `0006_settings_backup` → `0007_provider_probes`，业务数据量不变 |
| 后端测试 | **PASS** | `212 passed`，Ruff 通过 |
| 前端测试 | **PASS** | ESLint、Vitest 6 项、Vite Build 通过 |
| 11 页面 Playwright | **PASS** | 11 个业务页面 + 管理中心均 HTTP 200，页面无 JS 异常 |
| Docker 运行最新代码 | **PASS** | backend/frontend 容器 healthy，关键文件哈希与工作区一致 |
| 真实 LLM 生成 | **BLOCKED** | DeepSeek 返回 HTTP 402，账户额度不足；未伪造回答 |
| 真实 Embedding/Rerank/OCR/Judge | **BLOCKED / NOT VERIFIED** | `DASHSCOPE_API_KEY` 为空，未发起真实调用 |

## 1. `/admin` 404 根因与修复

### 1.1 根因

1. `LoginView.vue` 的 `goHome()` 对管理员执行 `router.push('/admin')`。
2. `frontend/src/router/index.js` 中不存在 `/admin` 路由，最终落入 `not-found`。
3. 旧的 `AdminKbView.vue` 未被路由注册，且内部仍引用不存在的 `/tools`。
4. Nginx 已配置 `try_files $uri $uri/ /index.html`，SPA fallback 正常；404 来自前端路由缺失，而不是 Nginx。
5. 后端 `/api/auth/users` 已使用 `require_admin`，权限校验本身有效；缺口在页面入口与前端守卫。

### 1.2 修复

- 新增 `frontend/src/views/AdminView.vue`：
  - 页面加载时调用 `/api/auth/me`，以服务端角色为准；
  - 非管理员直接重定向 `/chat`；
  - 展示真实用户列表（`/api/auth/users`）、统计、指标与审计事件；
  - 提供知识库、文档、模型、可观测性、设置等管理入口。
- 路由新增 `/admin`，设置 `requiresAuth + requiresAdmin`。
- 路由守卫：未登录 → `/login`；普通用户访问管理员页面 → `/chat`。
- Dashboard 与 Observability 的后端数据接口本身要求管理员，因此同步标记为 `requiresAdmin`，避免普通用户进入后触发 403。
- 侧边栏按角色过滤“管理中心 / 仪表盘 / 可观测性”。
- 后端权限未弱化：普通用户直接调用 `/api/auth/users` 仍返回 403。

### 1.3 浏览器验证

| 场景 | 结果 | 证据 |
| --- | --- | --- |
| 管理员登录 | HTTP 200，最终 URL `/admin` | `evidence/playwright_final_defect.json` → `admin.login_http_status` |
| 管理员刷新 `/admin` | HTTP 200，页面仍为管理中心 | `admin.refresh_http_status=200` |
| 普通用户访问 `/admin` | 重定向 `/chat` | `normal_user.admin_final_url` |
| 普通用户调用管理员接口 | HTTP 403 | `normal_user.backend_users_api.status=403` |
| 未登录访问 `/admin` | 重定向 `/login` | `unauthenticated.final_url` |
| 退出登录 | token 清空，再访问 `/admin` 回到 `/login` | `admin.after_logout_token=null` |

截图：`screenshots/final_defect/final_00_admin_after_login.png`、`final_12_admin.png`、`final_16_normal_user_admin_redirect.png`、`final_17_anonymous_admin_redirect.png`。

## 2. Provider Probe 持久化

### 2.1 数据模型

新增 `backend/app/models/provider.py` 的 `ProviderProbeRecord`：

- `id`
- `provider_type`（llm / embedding / rerank / ocr / judge）
- `provider`
- `model`
- `endpoint`（仅 scheme/host/path，去掉 userinfo、query、fragment）
- `state`
- `configured`
- `degraded`
- `error_code`
- `error_category`
- `latency_ms`
- `response_status`
- `safe_message`（经 `redact_secrets` 脱敏）
- `request_id`
- `checked_at`

不保存 API Key、Authorization、请求体或原始异常堆栈。

### 2.2 状态语义

- `CONFIGURED`：凭据已配置，尚未验证。
- `AVAILABLE` / `PASS`：最近一次真实最小调用成功。
- `QUOTA_EXHAUSTED`：账户额度或余额不足。
- `AUTH_ERROR`：认证失败。
- `DEGRADED`：正在使用本地降级能力。
- `BLOCKED`：外部条件阻塞（无凭据等）。
- `NOT VERIFIED`：尚未验证。
- `DISABLED`：用户主动禁用。

查询始终按 `checked_at DESC, id DESC` 取最新记录，因此历史成功不会覆盖之后的失败。记录超过 `PROVIDER_PROBE_STALE_SECONDS`（默认 900 秒）后标记 `stale=true`；模型目录会把过期 Probe 降级为 `CONFIGURED` 并要求重新检查，不会继续显示当前 `AVAILABLE`。

### 2.3 API

- `POST /api/models/providers/probe`
  - 执行一次真实最小 Probe；
  - 写入 `provider_probe_records`；
  - 响应包含完整脱敏 `probe` 对象。
- `GET /api/models/providers/probes`
  - 支持 `provider_type`、`provider`、`state`、`limit` 过滤。
- `GET /api/models/providers/probes/latest`
  - 每种能力返回最近一次记录。

### 2.4 在线证据

2026-12-01 14:48:12 UTC（本地 22:48:12）执行一次真实 DeepSeek 最小 Probe：

- HTTP 200（本项目 API）
- 上游 HTTP：`402 Payment Required`
- `state=QUOTA_EXHAUSTED`
- `error_code=provider_quota`
- `error_category=quota`
- `latency_ms=595.496`
- `endpoint=https://api.deepseek.com`
- `request_id=req_5dd275ef6fadc68c`
- `safe_message=账户额度或余额不足，请检查账户额度与计费。`

页面刷新后仍可从后端读取同一记录；后端容器重启后记录仍存在：

- 重启前历史：2 条（id 1、2）
- 重启后 `latest`：id 2，`QUOTA_EXHAUSTED`
- 重启后历史：2 条

截图：`final_12_models_after_probe.png`、`final_13_models_after_reload.png`。

## 3. 数据库迁移

- 当前版本：`0006_settings_backup`
- 新版本：`0007_provider_probes`
- 迁移文件：`backend/migrations/versions/0007_provider_probes.py`
- 迁移前备份：容器卷内 `/app/data/backups/pre-0007-app-20261201-142728.db`（389120 字节）
- 先在数据库副本 `E:\RAG-Studio\.runtime\app-pre0007.db` 上执行升级验证，再重建生产容器。

迁移前后业务数据：

| 表 | 迁移前 | 迁移后 |
| --- | --- | --- |
| users | 15 | 15（验收新增 2 个隔离 QA 用户后为 17） |
| knowledge_bases | 3 | 3 |
| documents | 5 | 5 |
| chunks | 11 | 11 |

未删除、未重建任何业务表；`provider_probe_records` 为新增表。回滚方案为 `alembic downgrade 0006_settings_backup`，仅删除该新表。

## 4. Models 页面按模型展示

模型目录现在返回并展示：

- Provider 与模型名称
- 凭据所属 Provider
- 凭据是否存在（只显示已配置/未配置）
- 当前配置状态
- 最近一次 Probe 状态与时间
- HTTP 状态、延迟、错误分类
- 是否降级、是否需要重新 Probe

在线结果（DeepSeek 为当前 LLM Provider，DashScope Key 为空）：

| 模型 | Provider | 凭据 | 状态 | 最近 Probe |
| --- | --- | --- | --- | --- |
| `qwen-plus` / `qwen-turbo` / `qwen-max` / `qwen-long` / `qwen3-max` | dashscope | 未配置 | BLOCKED | 未检测 |
| `deepseek-chat` | deepseek | 已配置 | QUOTA_EXHAUSTED | 402 / 2026-12-01 14:48:12 |
| `deepseek-reasoner` | deepseek | 已配置 | CONFIGURED | 未检测 |

DeepSeek Key 不会被传给 DashScope；DashScope Embedding/Rerank/OCR/Judge 仍使用独立 `DASHSCOPE_API_KEY`。

## 5. Token 统计口径

新增 `backend/app/observability/llm_usage.py`，统一记录：

| 指标 | 含义 |
| --- | --- |
| `http_requests_total` | HTTP 请求次数（middleware） |
| `provider_probe_total` | Provider Probe 次数（按能力与状态） |
| `llm_generation_requests_total` | 模型实际生成请求（chat/agent/judge/ocr，按 success/failure/blocked） |
| `llm_prompt_tokens_total` | Prompt Tokens |
| `llm_completion_tokens_total` | Completion Tokens |
| `llm_tokens_total` | Total Tokens |
| `llm_cached_tokens_total` | Provider 返回的缓存 Token（DashScope `prompt_tokens_details.cached_tokens` / DeepSeek `prompt_cache_hit_tokens`） |
| `llm_usage_total` | `REPORTED` / `MISSING`，用于判断 Token 是否为 UNKNOWN |
| `llm_cost_total` | 仅在配置单价时写入的估算成本 |
| `llm_cost_unknown_total` | 未配置单价时的 UNKNOWN 计数，不写 0 成本 |

Probe 不计入 `llm_generation_requests_total` 或任何 Token 指标；测试 `test_probe_records_do_not_count_as_generation_tokens` 已验证。

Provider 未返回 usage 时：

- `llm_usage_total{status="MISSING"}` 增加；
- 不写 Token 数值；
- Observability 页面显示 `UNKNOWN`，而不是 0。

在线 Observability 页面（Probe 两次、无成功生成）：

- HTTP 请求数：181
- Provider Probe 次数：2
- 模型生成请求数：0
- Prompt / Completion / Total / 缓存 Tokens：无数据
- 成本估算：UNKNOWN

## 6. 成本统计

- 仅在 `LLM_PRICE_INPUT_PER_1K` 与 `LLM_PRICE_OUTPUT_PER_1K` 均已配置时计算 `KNOWN` 成本。
- 价格来源与生效时间通过 `LLM_PRICE_SOURCE`、`LLM_PRICE_EFFECTIVE_AT` 写入指标标签，页面展示。
- 未配置价格时写 `llm_cost_unknown_total`，不写 `llm_cost_total=0`，避免把 UNKNOWN 误读为免费。
- 失败请求不记录成本。
- 当前环境未配置价格，页面显示 `UNKNOWN`，未虚构金额。

## 7. 自动化测试

### 后端

```bash
docker exec rag-dev sh -c 'cd /repo/backend && python -m pytest -q'
docker exec rag-dev sh -c 'cd /repo/backend && python -m ruff check app tests migrations'
```

结果：

- pytest：`212 passed, 6 warnings`
- Ruff：`All checks passed!`
- 警告为 Alembic `path_separator` 弃用提示与 Milvus Lite 进程退出日志，不是测试失败。

新增/覆盖：

- `tests/test_provider_probe_persistence.py`
  - 最新失败不被旧成功覆盖
  - 历史过滤与脱敏
  - 过期标记
- `tests/test_management_api.py`
  - Probe 历史持久化、过滤、latest
  - Probe 不计入生成 Token
  - 受控成功状态持久化（明确为测试桩，不代表真实外部调用）
- `tests/test_observability.py`
  - usage MISSING → UNKNOWN
  - Prompt / Completion / Cached / Total 分开统计
- `tests/conftest.py`
  - 强制测试环境 `LLM_PROVIDER=dashscope`、`DASHSCOPE_API_KEY=""`、`DEEPSEEK_API_KEY=""`，防止测试误用真实凭据。

### 前端

```bash
cd frontend
npm run lint
npm test
npm run build
```

结果：

- ESLint：通过
- Vitest：2 个文件、6 项测试通过
- Vite Build：通过（仅有 chunk 体积提示）

## 8. 11 页面 Playwright 验收

管理员登录后逐页访问，全部 HTTP 200、等待文本存在、页面 API 错误 0：

| 页面 | HTTP | 页面加载 | Console 错误 | API 错误 |
| --- | --- | --- | --- | --- |
| Dashboard | 200 | PASS | 0 | 0 |
| Knowledge Bases | 200 | PASS | 0 | 0 |
| Documents | 200 | PASS | 0 | 0 |
| Chunk Explorer | 200 | PASS | 0 | 0 |
| Retrieval Lab | 200 | PASS | 0 | 0 |
| Chat | 200 | PASS（真实生成受额度 BLOCKED） | 0 | 0 |
| Agent Trace | 200 | PASS | 0 | 0 |
| Evaluation | 200 | PASS（Judge 受凭据 BLOCKED） | 0 | 0 |
| Models | 200 | PASS | 0 | 0 |
| Observability | 200 | PASS | 0 | 0 |
| Settings | 200 | PASS | 0 | 0 |
| 管理中心 `/admin` | 200 | PASS | 0 | 0 |

- `page_errors=0`
- 全局 `console_errors=1`，来自普通用户权限测试中故意调用 `/api/auth/users` 得到的 403，属于预期证据。
- 截图 19 张：`reports/provider_no_credit_mode/screenshots/final_defect/`
- 原始结果：`reports/provider_no_credit_mode/evidence/playwright_final_defect.json`

## 9. Docker 与运行状态

| 项目 | 值 |
| --- | --- |
| backend 镜像 | `sha256:7dfc31fad5632733832b7d6eea4be628c1be68f3335d349813fc95883a939b0a` |
| backend 镜像构建时间 | 2026-12-01T14:42:43Z |
| frontend 镜像 | `sha256:895195816afa9fb9aa7e98e103f1492da49975195811a0c21a97ea4e890757a7` |
| frontend 镜像构建时间 | 2026-12-01T14:47:42Z |
| backend 容器 | `rag-studio-backend`，healthy，`0.0.0.0:8000->8000` |
| frontend 容器 | `rag-studio-frontend`，healthy，`0.0.0.0:18080->80` |
| 数据卷 | `rag-studio-data`，保留，未执行 `down -v` |
| Alembic | `0007_provider_probes` |
| `/api/health` | HTTP 200 |
| 前端首页 | HTTP 200 |

运行代码一致性：

- `app/api/models.py`、`provider_gateway.py`、`provider_probe_store.py`、`models/provider.py`、`observability/llm_usage.py` 的容器内 SHA256 与工作区完全一致。
- 前端入口 `assets/index-CTuYZV-f.js` 的容器响应哈希与本地 `frontend/dist` 一致。

## 10. Git 与安全

- 修复前 HEAD：`befe960`
- 本次提交：`9951e4aaf549a8627ed404c5f2c54cb3e77012db`（`9951e4a`）
- 提交信息：`fix(v2): complete admin routing and provider observability`
- 未推送、未合并 main、未部署外部生产。
- `backend/.env` 与 `.runtime/` 均被 `.gitignore` 忽略。
- 工作区变更与证据文件未发现 `sk-` 形式密钥。
- 测试新增 2 个明确命名的隔离 QA 用户：`qa_perm_*`（用于普通用户权限验证），未删除任何用户数据。

## 11. 剩余 BLOCKED / NOT VERIFIED

| 项目 | 状态 | 原因 |
| --- | --- | --- |
| DeepSeek 真实 LLM 生成 | **BLOCKED** | 账户额度不足，上游 HTTP 402；未伪造回答 |
| DeepSeek Token 真实 usage | **NOT VERIFIED** | 无成功生成响应，无法取得真实 usage |
| DashScope Embedding | **BLOCKED** | `DASHSCOPE_API_KEY` 为空 |
| DashScope Rerank | **BLOCKED** | 同上；本地 lexical 降级可用 |
| OCR | **BLOCKED** | 同上 |
| Judge | **NOT VERIFIED** | 同上 |
| Probe 成功状态的“真实外部调用” | **NOT VERIFIED** | 仅用受控测试桩验证成功状态持久化，未冒充真实成功 |
| 普通用户 Settings 备份/全局配置权限 | **NOT VERIFIED** | 本轮未执行普通用户 Settings 深度验收；备份接口仍为管理员权限 |
| 指标跨后端重启持久化 | **PARTIAL** | 指标为进程内计数器，重启归零；Probe 历史已持久化 |

## 12. 验收结论

本轮修复的完成条件：

- `/admin` 404：**PASS**
- Probe 结果持久化：**PASS**
- Models 按模型展示真实状态：**PASS**
- Token 统计口径：**PASS**
- 成本 UNKNOWN 语义：**PASS**
- 数据库迁移安全：**PASS**
- 后端测试：**PASS**
- 前端测试：**PASS**
- 登录后 11 页面 E2E：**PASS**
- Docker 运行最新代码：**PASS**
- Git 工作区：提交前已检查，提交后保持干净

真实模型能力仍受外部额度/凭据限制，保持 **BLOCKED / NOT VERIFIED**，不计入 PASS。
