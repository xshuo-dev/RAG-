# 安全审计报告（RCF-04）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 审计范围：API 鉴权、权限隔离、上传安全、配置与密钥、日志脱敏、容器暴露
- 结论：**PASS（本地候选环境）**；生产加固项见第 6 节

## 1. API 鉴权与权限隔离

使用真实 HTTP 请求验证，证据：`reports/rc_final/evidence/security_auth_checks.json`。

| 检查项 | 结果 | 状态 |
| --- | --- | --- |
| 匿名访问 `/api/metrics` | HTTP 401 | PASS |
| 匿名访问知识库接口 | HTTP 401 | PASS |
| 普通用户访问管理员接口 `/api/auth/users` | HTTP 403 | PASS |
| 普通用户访问 `/api/metrics` | HTTP 403 | PASS |
| 普通用户访问 `/api/audit/events` | HTTP 403 | PASS |
| 普通用户访问他人知识库 | HTTP 403 | PASS |
| 普通用户访问他人知识库文档 | HTTP 403 | PASS |
| 篡改 JWT 后访问 | HTTP 401 | PASS |
| 管理员正常访问知识库 | HTTP 200 | PASS |

未发现越权读取、IDOR 或通过参数绕过权限的路径。

## 2. 上传安全

证据：`reports/rc_final/evidence/security_upload_checks.json`。

| 检查项 | 结果 | 状态 |
| --- | --- | --- |
| 不支持扩展名（`probe.bat`） | HTTP 400，未落库 | PASS |
| 文件名清洗 | `Path(filename).name` + 控制字符/保留字符过滤 | PASS |
| 上传大小限制 | 20 MiB，超限拒绝 | PASS |
| 上传频率限制 | 20/min per admin | PASS |
| 内容类型与扩展名校验 | 按扩展名白名单 + MIME/内容探测 | PASS |

`sanitize_filename` 同时做 NFKC 归一化、路径分隔符剔除、长度截断，未发现路径穿越入口。

## 3. 配置与密钥

| 检查项 | 结果 | 状态 |
| --- | --- | --- |
| `backend/.env` 是否被 Git 跟踪 | 否，`.gitignore` 排除 | PASS |
| `backend/.env` 是否进入 Docker 镜像 | 否（镜像内 `/app` 无 `.env`） | PASS |
| 历史提交是否出现 `sk-` 密钥 | 未发现（排除 reports） | PASS |
| 代码中是否硬编码 JWT_SECRET | 未发现 | PASS |
| 前端静态文件是否包含密钥 | 未发现，前端只读配置状态 | PASS |
| 默认管理员密码 | 启动时生成随机密码写入 `backend/data/bootstrap_admin.txt`（600 权限，已忽略） | PASS |
| 弱密码拦截 | `123456/password/admin/changeme` 等被拒绝 | PASS |
| 备份包敏感文件 | 现有 2 个备份 zip 均不含 `.env` / secret 文件 | PASS |

## 4. 日志脱敏

- Provider 错误统一经 `redact_secrets()` 处理，覆盖 `sk-*`、`Bearer *`、`api_key=`、`Authorization:`。
- Provider 错误响应体只用于错误分类，不写入日志。
- Uvicorn access log 关闭，避免 URL/头部进入日志。
- 对 backend 容器最近 40 分钟日志（394 行）扫描：

| 模式 | 命中数 |
| --- | --- |
| `sk-[A-Za-z0-9]{16,}` | 0 |
| `Bearer <token>` | 0 |
| `Authorization` | 0 |
| JWT 结构 | 0 |

证据：`reports/rc_final/evidence/security_log_scan.json`。

## 5. 容器与网络暴露

| 检查项 | 现状 | 评估 |
| --- | --- | --- |
| backend 端口 | `0.0.0.0:8000` | 本地候选可接受，生产应仅内网/反代 |
| frontend 端口 | `0.0.0.0:18080` | 本地候选可接受 |
| CORS | `CORS_ORIGINS` 可配置，compose 默认 `http://localhost` | PASS（需按域名收紧） |
| Docker volume | `rag-studio-data` 保留，未删除 | PASS |
| 容器用户 | 未做非 root 运行改造 | PARTIAL（生产加固项） |

## 6. 残余风险与生产加固建议

1. 生产环境需在反向代理层启用 HTTPS，并限制 backend 8000 仅内网访问。
2. 建议容器以非 root 用户运行，并增加只读根文件系统。
3. 建议增加登录失败限流与账号锁定策略。
4. 建议补充 CSP、`X-Frame-Options` 等安全响应头。
5. SQLite 适合单实例候选版本；多副本部署需迁移到服务端数据库。
6. 备份恢复必须在隔离环境演练后才能用于生产切换（本轮已在隔离目录验证，见 Docker/备份证据）。

## 7. 状态

| 项目 | 状态 |
| --- | --- |
| 鉴权与权限隔离 | PASS |
| 上传与路径安全 | PASS |
| 密钥与配置隔离 | PASS |
| 日志脱敏 | PASS |
| 生产网络与容器加固 | PARTIAL |
