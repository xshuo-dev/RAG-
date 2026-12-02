# RAG Studio V2 安全漏洞审计

日期：2026-12-02
范围：`E:\RAG-Studio`（分支 `fix/v2-provider-no-credit-mode`）
方式：源码审计 + 隔离测试账号动态验证 + 依赖扫描
约束：未修复代码，未改动正式业务数据，未执行破坏性测试

## 一、结论摘要

| 等级 | 数量 | 说明 |
|---|---|---|
| 高危 | 3 | 跨知识库分块泄露、普通用户可改全局配置、普通用户可切换 Provider |
| 中危 | 8 | 登录无防爆破、弱口令策略、令牌不失效、默认知识库自动授权、重解析越权、评估接口无配额、容器 root、缺少 CSP/HSTS |
| 低危 | 6 | 用户名枚举、路径/环境信息泄露、公开 OpenAPI、健康接口信息、Server 头、单进程限流 |

整体判断：**FAIL**。当前不具备面向多用户/公网直接发布的安全条件；在完成高危项修复前，只适合受控内网或单用户使用。

## 二、动态验证环境

- 使用临时注册账号（6 位弱口令，验证策略）与临时管理员会话。
- 临时账号、会话、成员关系在测试后全部删除。
- 全局配置修改后已恢复原值；Provider 切换后已切回原 Provider。
- 未读取、输出或提交任何 API Key / JWT Secret。

## 三、高危问题

### H-1 分块接口跨知识库泄露（FAIL）

位置：`backend/app/services/knowledge_service.py:247`、`backend/app/api/kb_document.py:190`

`/api/chunks` 仅在传入 `kb_id` 时校验知识库权限；使用 `document_id` 或不传筛选条件时，只过滤 `active=True`，没有按用户可访问知识库收敛。

动态证据（临时用户已移除全部知识库成员关系）：

```
GET /api/knowledge-bases        -> 200, total=0
GET /api/documents/1/detail     -> 403
GET /api/chunks                 -> 200, total=8 items=3
GET /api/chunks?document_id=1   -> 200, total=1 items=1
```

影响：任意登录用户可读取其他知识库的全部分块正文，属于跨租户数据泄露；当前库只有默认知识库有数据，但代码路径对任意知识库成立。

修复建议：

1. 分块查询必须始终基于 `accessible_kb_ids(db, user)` 过滤 `ChunkRecord.kb_id`。
2. 传入 `document_id` 时先校验文档所属知识库可读。
3. 增加跨用户/跨知识库回归测试。

### H-2 普通用户可修改全局运行时配置（FAIL）

位置：`backend/app/api/settings.py:141`、`backend/app/api/settings.py:157`、`backend/app/services/settings_service.py:181`

`PUT /api/settings/{group}` 与 `/reset` 只要求登录，没有 `require_admin`，且会直接 `setattr(settings, ...)` 影响全局检索/分块/模型参数。

动态证据（普通临时用户）：

```
PUT /api/settings/retrieval {"changes":{"retrieve_top_k":11}} -> 200
GET /api/settings/retrieval                                   -> retrieve_top_k=11
```

影响：任意注册用户可修改所有用户的召回条数、分块参数、模型配置等，造成数据完整性破坏或全站不可用。

修复建议：写入类配置接口改为 `require_admin`；用户级偏好继续走 `/api/settings/user`。

### H-3 普通用户可切换 Provider / 重置熔断 / 触发探测（FAIL）

位置：`backend/app/api/models.py:320`、`backend/app/api/models.py:332`、`backend/app/api/models.py:361`

`/api/models/providers/switch`、`/probe`、`/rerank/reset` 仅要求登录。

动态证据（普通临时用户）：

```
POST /api/models/providers/switch {"provider_type":"rerank","provider":"lexical"} -> 200
     from=dashscope to=lexical
```

影响：任意用户可切换全局 LLM/Embedding/Rerank Provider，导致其他用户的问答失败或走错模型；`probe` 还可被用于消耗外部额度（当前账户无额度）。

修复建议：三个接口全部改为 `require_admin`；`probe` 增加管理员审计与频率限制。

## 四、中危问题

### M-1 登录无频率限制/锁定（FAIL）

位置：`backend/app/api/auth.py:76`、`backend/app/core/rate_limit.py`

连续 10 次错误登录全部返回 `401`，没有 `429` 或锁定；bcrypt 校验也会消耗 CPU。

建议：按 IP + 用户名做滑动窗口限制、失败计数锁定、告警；成功登录后清零。

### M-2 注册/改密口令最低仅 6 位（FAIL）

位置：`backend/app/schemas/user.py`

动态验证：`POST /api/auth/register` 使用 6 位口令返回 `201`。

建议：统一至少 10–12 位并校验常见弱口令；与管理员引导口令策略保持一致。

### M-3 改密后旧 JWT 仍有效（FAIL）

位置：`backend/app/api/auth.py:121`、`backend/app/core/security.py`

动态验证：临时用户改密后，改密前签发的 token 访问 `/api/auth/me` 仍返回 `200`。

影响：口令泄露后即使改密，攻击者仍可使用旧 token 最长 12 小时。

建议：增加 `token_version`/`password_changed_at` 声明并在鉴权时校验；或引入 jti 黑名单。

### M-4 注册即自动获得默认知识库读权限（PARTIAL）

位置：`backend/app/core/knowledge_scope.py:15`

`ensure_default_scope` 会给所有非管理员用户补默认知识库 `read` 成员关系；叠加开放注册后，任何访问者注册即可读取默认知识库内容。

建议：明确产品策略；多租户场景改为邀请/审批/显式授权，不要自动授予。

### M-5 只读成员可触发文档重解析（FAIL，代码审计）

位置：`backend/app/api/kb_document.py:280`

`retry-parse` 使用 `_load_doc_with_access`（只校验读权限），会重新解析、切块并改写索引状态。默认知识库的所有用户都有读权限，因此任意注册用户都可触发写操作。

本轮未执行该调用，避免改动正式文档与索引；结论来自代码路径审计。

建议：改为 `_require_kb_write` 或管理员专用。

### M-6 评估导入/任务缺少配额（FAIL）

位置：`backend/app/schemas/evaluation.py:54`、`backend/app/api/evaluation.py`

`SampleImportIn.cases` 没有 `max_length`；评估任务无用户配额/并发限制，可批量提交消耗 CPU、数据库与外部 Judge 调用。

建议：限制单次导入条数、用户数据集/任务配额、任务并发数。

### M-7 容器以 root 运行且缺少加固（FAIL）

证据：`docker exec rag-studio-backend id -u` → `0`；前端同样为 `0`。Dockerfile 无 `USER`，Compose 无 `read_only`、`cap_drop`、`no-new-privileges`。

建议：使用非 root 用户、只读根文件系统、`cap_drop: [ALL]`、`security_opt: [no-new-privileges:true]`。

### M-8 缺少 CSP/HSTS（PARTIAL）

位置：`backend/app/core/security_headers.py`、`frontend/nginx.conf`

已有 `nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy`；缺少 `Content-Security-Policy` 与 `Strict-Transport-Security`。当前为 HTTP 本地部署，HSTS 需在 HTTPS 入口配置。

建议：生产域名启用 HTTPS 后添加 HSTS；为前端增加最小可用 CSP（至少 `default-src 'self'`）。

## 五、低危问题

| 编号 | 问题 | 证据 | 建议 |
|---|---|---|---|
| L-1 | 用户名枚举 | `GET /api/auth/check-username` 公开；注册重复返回 409 | 加限流或改为统一模糊响应 |
| L-2 | 绝对路径泄露 | `/api/settings/server` 返回 SQLite/Milvus/上传/备份绝对路径 | 仅管理员可见或脱敏 |
| L-3 | 安全状态泄露 | `/api/settings/security` 返回管理员用户名、密钥是否配置 | 仅管理员可见 |
| L-4 | OpenAPI/Docs 公开 | `/openapi.json`、`/docs` 未认证返回 200 | 生产关闭或加管理员保护 |
| L-5 | 健康接口信息 | `/api/health` 暴露环境、Provider、模型名、凭据是否配置 | 精简为 `status/version` |
| L-6 | Server 头 | 响应含 `Server: uvicorn` | 反向代理统一改写或隐藏 |
| L-7 | 限流为单进程内存 | 服务重启清零，多 worker 不共享 | 多实例部署改用 Redis 等共享限流 |

## 六、通过的检查（PASS）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 未认证访问业务接口 | PASS | `/api/chunks`、`/api/settings`、`/api/documents` 均 401 |
| 管理员路由隔离 | PASS | 普通用户访问 documents/stats/backups/users/metrics 均 403 |
| 会话 IDOR | PASS | 普通用户读取管理员会话返回 404 |
| 上传目录穿越 | PASS | 文件名 `../../evil.txt` 解析结果为 `evil.txt` |
| 上传 MIME 伪造 | PASS | `.pdf` 伪造内容返回 400 `mime_mismatch` |
| DOCX 压缩炸弹防护 | PASS | 条目数、解压体积、压缩比均有限制 |
| DOCX XXE | PASS | python-docx 使用 `resolve_entities=False` |
| HTML 解析 | PASS | 使用标准库 `HTMLParser`，脚本/样式内容被跳过 |
| SQL 注入 | PASS | 全部使用 SQLAlchemy 参数化查询，未发现拼接 SQL |
| 命令注入 | PASS | 子进程仅固定 `git` 参数 |
| SSRF | PASS | Provider Base URL 仅来自环境配置，无用户可控 URL |
| 存储型 XSS | PASS | 前端无 `v-html`/`innerHTML`，内容均走 Vue 文本插值 |
| CSRF | PASS | 使用 `Authorization: Bearer`，不依赖 Cookie |
| JWT 密钥强度 | PASS | 非 test 环境强制 ≥32 位 |
| 密钥入库 | PASS | `.env`/数据库/引导口令均未跟踪；历史无 key-like 字符串 |
| 日志脱敏 | PASS | 近 6 小时日志未发现 key/Bearer 明文 |
| 备份排除密钥 | PASS | 备份只复制 `.env.example`，不复制 `.env` |
| 依赖漏洞（前端） | PASS | `npm audit`：0 vulnerabilities |
| 依赖漏洞（后端） | PASS | `pip-audit` 仅报告 `pip` 工具链自身，运行依赖未发现 |

## 七、修复优先级

1. **立即**：H-1、H-2、H-3（越权/数据泄露），M-5（重解析写权限）。
2. **发布前**：M-1、M-2、M-3、M-4、M-6、M-7。
3. **加固**：M-8、L-1 至 L-7。

## 八、说明

- 本轮仅审计，未修改任何业务代码；上述修复需另行授权。
- 动态测试使用隔离临时账号，测试后已删除；全局配置与 Provider 已恢复原值。
- 未执行压力测试、破坏性安全测试或任何付费模型调用。
