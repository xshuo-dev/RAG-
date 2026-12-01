# 安全与稳定性验收报告（V7）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：只读安全检查，未对外部生产服务执行破坏性测试
- 证据：`evidence/security_stability.txt`、`evidence/restore_traceback.txt`

## 一、身份认证与用户数据隔离

| 检查项 | 结果 | 结论 |
| --- | --- | --- |
| 无 token 访问受保护接口 | `/api/knowledge-bases` → 401 | PASS |
| 普通用户越权访问 admin 知识库 | id=3 → 403 | PASS |
| 普通用户访问备份接口 | `/api/backups` → 403 | PASS |
| 新用户默认授权隔离 | 仅可见被授权的默认知识库，其余按成员隔离 | PASS |
| 非 admin accessible_kb_ids | 仅返回成员授权的 kb_id | PASS |

认证与数据隔离有效，越权被正确拦截。**PASS**。

## 二、上传校验与路径遍历

| 检查项 | 结果 | 结论 |
| --- | --- | --- |
| 不支持的扩展名上传 | `.exe` → 400 | PASS |
| 恶意路径文件名 | `../../../etc/passwd.txt` → 保存为 `passwd.txt`（basename 防穿越） | PASS |
| 嵌套路径文件名 | `a/b/../../c/ok.txt` → 保存为 `ok.txt` | PASS |

上传扩展名校验与路径穿越防护有效。**PASS**。

## 三、SQL 注入 / XSS / 敏感配置

- **SQL 注入**：数据访问使用 SQLAlchemy ORM 参数化查询，未发现字符串拼接 SQL。**PASS**。
- **XSS**：前端未使用 `v-html` 渲染用户/文档内容（以文本插值为主），后端响应 `X-Content-Type-Options=nosniff`，降低 XSS 风险。**PASS**。
- **敏感配置泄漏**：敏感环境变量不可经接口修改（`sensitive_env_writable=False`），接口不回显真实密钥。**PASS**。

## 四、安全响应头

- **后端 uvicorn**：`X-Content-Type-Options=nosniff`、`X-Frame-Options=DENY`、`Referrer-Policy=no-referrer`、`X-XSS-Protection=1; mode=block`。
- **前端 nginx**：`X-Content-Type-Options=nosniff`、`X-Frame-Options=DENY`、`Referrer-Policy=no-referrer`。

前后端安全头齐备。**PASS**。

## 五、日志脱敏

- 容器日志扫描 API Key（`sk-...`）命中 **0**。
- 容器日志扫描 JWT / 引导口令命中 **0**。

日志无密钥泄漏。**PASS**。

## 六、API 错误处理与限流

- **错误处理**：受保护接口鉴权失败返回 401/403，Provider 错误归一为 `ProviderHTTPError`，评估任务失败落库可定位。**PASS**。
- **Rate Limit**：`upload_limiter`、`retrieval_limiter`、`question_limiter` 在对应接口生效。**PASS**。

## 七、数据库完整性与 Docker 健康

| 检查项 | 结果 | 结论 |
| --- | --- | --- |
| 生产 SQLite `integrity_check` | `ok` | PASS |
| 备份 SQLite `integrity_check` | `ok` | PASS |
| `rag-studio-backend` 容器 | healthy | PASS |
| `rag-studio-frontend` 容器 | healthy | PASS |

**PASS**。

## 八、备份可恢复性（稳定性）

- 生产存储形态（named volume）下恢复、回滚、重启一致性验证通过（详见 `BACKUP_RESTORE_VALIDATION.md`）。
- 但恢复存在**非原子性缺陷**：Milvus 目录切换失败时抛出未捕获异常，形成 SQLite/Milvus 混合状态。此为稳定性待改进项，**记录不修复**。**PARTIAL**。

## 九、综合结论

| 维度 | 结论 |
| --- | --- |
| 身份认证与隔离 | PASS |
| 上传与路径遍历 | PASS |
| SQL 注入 / XSS / 敏感配置 | PASS |
| 安全响应头 | PASS |
| 日志脱敏 | PASS |
| 错误处理与限流 | PASS |
| 数据库完整性与容器健康 | PASS |
| 备份可恢复性 | PARTIAL（非原子性缺陷） |

安全与稳定性主体检查全部通过，未发现严重安全问题；唯一待改进项为备份恢复的非原子性（稳定性），已记录。整体 **PASS**（含 1 项稳定性 PARTIAL 改进项）。
