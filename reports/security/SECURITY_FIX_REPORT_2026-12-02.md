# RAG Studio V2 安全修复报告

日期：2026-12-02
分支：`fix/v2-provider-no-credit-mode`
修复前基线：`49b3c0b`（安全审计报告提交）
修复范围：`reports/security/SECURITY_AUDIT_2026-12-02.md` 中的 3 项高危、8 项中危、7 项低危
约束：未删除数据库/Milvus/上传文件/备份；未执行 `docker compose down -v`；未推送、未合并 `main`；未输出或提交任何密钥。

## 一、结论摘要

| 项目 | 结果 |
|---|---|
| 高危修复 | 3 / 3 PASS |
| 中危修复 | 6 PASS，2 PARTIAL |
| 低危修复 | 4 PASS，2 PARTIAL，1 PARTIAL（多副本架构限制） |
| 后端测试 | PASS（230 passed） |
| 后端静态检查 | PASS（Ruff） |
| 前端检查 | PASS（ESLint、Vitest 6 passed、Vite Build） |
| 依赖漏洞 | PASS（前端 0；后端运行依赖 0） |
| 容器加固 | PASS（非 root、只读根文件系统、能力最小化、回环绑定） |
| 总体判断 | **PASS（本批安全修复）**；剩余 PARTIAL 项已列明，不属于未处理的高危漏洞 |

说明：PARTIAL 项主要是产品策略（默认知识库授权）、配额模型（用户级并发/总量）和多副本共享限流，需要产品与部署架构决策，不能在不改变现有业务流程的前提下强行收口。

## 二、高危修复

| 编号 | 问题 | 修复 | 状态 |
|---|---|---|---|
| H-1 | `/api/chunks` 跨知识库泄露 | `list_chunks` 始终按 `accessible_kb_ids` 过滤 `ChunkRecord.kb_id`；传 `document_id` 时校验文档归属，无权限返回 403；新增跨库隔离测试 | PASS |
| H-2 | 普通用户可修改全局配置 | `PUT /api/settings/{group}`、`POST /api/settings/{group}/reset` 改为 `require_admin`；`GET /server`、`GET /security` 也改为管理员 | PASS |
| H-3 | 普通用户可切换 Provider / 探测 / 重置熔断 | `providers/switch`、`providers/probe`、`providers/rerank/reset` 改为 `require_admin`；前端对非管理员隐藏操作按钮 | PASS |

动态证据（隔离临时账号，测试后已删除）：

```text
GET  /api/chunks                     -> total=0（无知识库成员关系）
GET  /api/chunks?document_id=1       -> 403
PUT  /api/settings/retrieval         -> 403（普通用户）
GET  /api/settings/server            -> 403（普通用户）
POST /api/models/providers/switch    -> 403（普通用户）
```

## 三、中危修复

| 编号 | 问题 | 修复 | 状态 |
|---|---|---|---|
| M-1 | 登录无频率限制 | 新增按“IP + 用户名”10 次/60 秒、按 IP 30 次/60 秒限流；超限返回 429 + `Retry-After` | PASS |
| M-2 | 口令最低仅 6 位 | 注册/改密最低 10 位，拒绝常见弱口令；前后端提示同步 | PASS |
| M-3 | 改密后旧 JWT 仍有效 | JWT 增加 `pv`（口令哈希 SHA-256 前 16 位）；鉴权强制校验指纹，改密后旧 token 返回 401；无 `pv` 的历史 token 一律拒绝，升级后需重新登录一次 | PASS |
| M-4 | 注册自动获得默认知识库读权限 | 新增 `AUTO_GRANT_DEFAULT_KB` 开关，默认保持 `true` 以兼容单租户现有流程；多租户部署需设为 `false` | PARTIAL |
| M-5 | 只读成员可触发重解析 | `retry-parse` 增加知识库写权限校验（`can_admin_kb`），无权限返回 403 | PASS |
| M-6 | 评估导入/任务无配额 | 单次导入上限 500 条；导入、建任务、启动任务按用户限流（10 次/300 秒） | PARTIAL |
| M-7 | 容器 root 运行、缺少加固 | 后端 UID/GID 10001，前端 nginx 用户；`cap_drop: ALL`、`no-new-privileges`、只读根文件系统、`tmpfs` | PASS |
| M-8 | 缺少 CSP/HSTS | 后端与 nginx 均下发 CSP、HSTS；nginx 关闭 `server_tokens`；backend 关闭 `Server` 头 | PASS |

说明：

- M-4 仍保留单租户默认授权，是为了不破坏现有“注册即可查看默认知识库”的业务流程；开关已落地，多租户上线前必须显式关闭。
- M-6 已限制单次请求规模与请求频率，但尚未实现“每用户数据集总量 / 活跃任务并发”配额；需要新增配额表与产品规则，本轮未擅自改变业务流程。
- HSTS 头已下发，但当前本地为 HTTP，浏览器仅在 HTTPS 入口下实际生效；TLS 终止仍属于部署前置项。

## 四、低危修复

| 编号 | 问题 | 修复 | 状态 |
|---|---|---|---|
| L-1 | 用户名枚举 | 查重接口增加 20 次/60 秒限流；仍保留“是否存在”的明确返回以维持注册体验 | PARTIAL |
| L-2 | 绝对路径泄露 | `/api/settings/server` 改为管理员可见；前端非管理员隐藏系统信息卡片 | PASS |
| L-3 | 安全状态泄露 | `/api/settings/security` 改为管理员可见；前端非管理员隐藏安全状态卡片 | PASS |
| L-4 | OpenAPI/Docs 公开 | 新增 `OPENAPI_ENABLED`，默认 `false`；`/docs`、`/redoc`、`/openapi.json` 返回 404 | PASS |
| L-5 | 健康接口信息过多 | `/api/health` 仅返回 `status/app/version` | PASS |
| L-6 | `Server` 头泄露 | uvicorn `--no-server-header`；nginx `server_tokens off`（前端仅显示 `nginx`，无版本） | PASS |
| L-7 | 限流为单进程内存 | 当前单副本部署可用；多副本需 Redis 等共享存储 | PARTIAL |

## 五、额外发现并修复

| 问题 | 修复 | 状态 |
|---|---|---|
| frontend 健康检查仍访问 80 端口，容器长期 `unhealthy` | 健康检查改为 `127.0.0.1:8080` | PASS |
| frontend 端口发布到 `0.0.0.0:18080`，局域网可访问 | 改为 `127.0.0.1:${FRONTEND_PORT:-18080}:8080` | PASS |
| 运行时 pip 25.0.1 存在工具链漏洞 | 镜像构建时升级到 pip 26.3；虚拟环境同步升级 | PASS |

## 六、测试与验证

### 6.1 后端

```text
cd E:\RAG-Studio\backend
..\.venv\Scripts\python.exe -m pytest -q
=> 230 passed, 6 warnings in 83.51s

..\.venv\Scripts\python.exe -m ruff check app tests
=> All checks passed!
```

说明：pytest 结束后 milvus-lite 在进程退出阶段打印了 `I/O operation on closed file` 的清理日志，属于第三方库 teardown 噪音，pytest 退出码为 0，230 项测试全部通过。

### 6.2 前端

```text
cd E:\RAG-Studio\frontend
npm run lint   => PASS
npm test       => 2 files / 6 tests passed
npm run build  => PASS（仅有 chunk > 500 kB 的体积提示，不是错误）
```

### 6.3 依赖扫描

```text
npm audit --registry=https://registry.npmjs.org
=> 0 vulnerabilities（prod 116 / dev 129 / total 273）

pip-audit -l -s osv
=> No known vulnerabilities found（pip 已升级到 26.3）
```

说明：内网 npm 镜像不实现 audit API，使用官方 registry 完成扫描；OSV 访问在首次尝试时出现 TLS EOF，重试后成功。

### 6.4 动态安全验证

```text
GET  /openapi.json                         -> 404
GET  /docs                                 -> 404
POST /api/auth/register（6 位口令）         -> 422
POST /api/auth/login（连续错误）             -> 401 ... 429, 429（带 Retry-After）
改密前 token -> /api/auth/me               -> 200
改密后旧 token -> /api/auth/me             -> 401
改密后新 token -> /api/auth/me             -> 200
```

临时账号、会话、成员关系均在验证后删除；未改动正式知识库、文档、Milvus 集合或备份。

### 6.5 容器状态

```text
rag-studio-backend    Up (healthy)    127.0.0.1:8000->8000/tcp
rag-studio-frontend   Up (healthy)    127.0.0.1:18080->8080/tcp

backend  /proc/1/status  Uid/Gid = 10001/10001
frontend /proc/1/status  Uid/Gid = 101/101
backend  pip 26.3
```

已验证：

- 后端 `read_only` 根文件系统下 `/app/data` 仍可写（临时探针文件创建/删除成功）。
- 前端 `read_only` 根文件系统 + `/tmp`、`/var/cache/nginx` tmpfs 下 nginx 正常启动并通过健康检查。
- `/api/health` 直连与经 18080 代理均返回 HTTP 200。
- `/openapi.json` 返回 404。
- `/app/data` 数据卷未删除、未重建；SQLite/Milvus/上传文件/备份保持原状。

## 七、变更文件

后端：

- `backend/app/api/auth.py`
- `backend/app/api/evaluation.py`
- `backend/app/api/kb_document.py`
- `backend/app/api/models.py`
- `backend/app/api/settings.py`
- `backend/app/core/config.py`
- `backend/app/core/knowledge_scope.py`
- `backend/app/core/rate_limit.py`
- `backend/app/core/security.py`
- `backend/app/core/security_headers.py`
- `backend/app/main.py`
- `backend/app/schemas/evaluation.py`
- `backend/app/schemas/user.py`
- `backend/app/services/knowledge_service.py`
- `backend/Dockerfile`
- `backend/docker-entrypoint.sh`（新增）
- `backend/tests/test_auth.py`
- `backend/tests/test_security.py`
- `backend/tests/test_api_contract.py`
- `backend/tests/test_management_api.py`
- `backend/tests/test_chunk_scope.py`（新增）

前端：

- `frontend/Dockerfile`
- `frontend/nginx.conf`
- `frontend/src/views/ChatView.vue`
- `frontend/src/views/LoginView.vue`
- `frontend/src/views/ModelsView.vue`
- `frontend/src/views/SettingsView.vue`

部署与文档：

- `docker-compose.yml`
- `backend/.env.example`
- `docs/operations/CONFIGURATION.md`
- `docs/operations/DEPLOYMENT.md`
- `reports/security/SECURITY_FIX_REPORT_2026-12-02.md`

## 八、剩余风险与 BLOCKED

| 项目 | 状态 | 说明 |
|---|---|---|
| 多租户默认知识库自动授权 | PARTIAL | 开关已提供；当前单租户默认保持开启，多租户部署必须设置 `AUTO_GRANT_DEFAULT_KB=false` |
| 用户级评估配额 | PARTIAL | 已有单次上限与频率限制；数据集总量/并发配额需后续 P 阶段实现 |
| 多副本共享限流 | PARTIAL / BLOCKED | 当前单副本满足；横向扩容前需接入 Redis 等共享限流 |
| 用户名枚举 | PARTIAL | 已限流；完全消除需改为统一模糊响应，会影响注册即时提示 |
| TLS/HSTS 实际生效 | NOT VERIFIED | 本地 HTTP 环境无法验证 HSTS 的浏览器强制效果；需 HTTPS 入口 |
| 真实模型调用 | BLOCKED | 与本批安全修复无关；Provider 账户额度仍为外部阻塞项 |

## 九、回滚方案

1. 代码回滚：在 `fix/v2-provider-no-credit-mode` 上 `git revert` 本次安全修复提交；不执行 `reset --hard`，不丢弃历史。
2. 容器回滚：使用修复前镜像/提交重新 `docker compose up -d --build`；数据卷 `rag-studio-data` 保持不变。
3. 配置回滚：删除 `AUTO_GRANT_DEFAULT_KB`、`OPENAPI_ENABLED` 即可回到代码默认值；不会修改数据库结构。
4. 如出现登录异常：保留数据库与用户数据，回滚 `security.py` 的 `pv` 校验；校验逻辑本身不会删除用户。严格校验上线后，改造前签发的旧会话需要重新登录一次。

## 十、最终结论

本批安全修复已完成并通过后端、前端、依赖扫描、容器与动态权限验证。3 项高危全部关闭；中危与低危中的剩余项均为产品策略或部署架构限制，已通过配置开关、限流和文档明确边界。

本报告所在提交为本次安全修复的独立 Git 提交；未推送远端、未合并 `main`、未删除任何持久化数据。
