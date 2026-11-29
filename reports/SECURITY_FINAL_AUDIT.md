# 最终安全审计报告（RAG Studio V2）

- 日期：2026-11-29
- 分支：`feat/v2-p0-p10`（已合并至 `main`，合并提交 `bdbd13f`）
- 审计范围：后端（pytest + Ruff）、前端（lint + build）、密钥扫描、依赖漏洞扫描、默认凭据、文件上传、路径穿越、权限隔离、Git 历史
- 总体结论：**PASS**（无高危发现；存在 1 项非阻断性提示见第 7 节）

## 1. 静态检查与测试

| 检查项 | 命令 | 结果 | 状态 |
|---|---|---|---|
| 后端静态检查 | `python -m ruff check app tests` | `All checks passed!` | **PASS** |
| 后端单元/集成测试 | `python -m pytest -q` | `107 passed` | **PASS** |
| 前端静态检查 | `npm run lint`（eslint） | 无错误，退出码 0 | **PASS** |
| 前端单元测试 | `npm test`（vitest） | `2 passed` | **PASS** |
| 前端生产构建 | `npm run build`（vite） | 构建成功，退出码 0 | **PASS** |
| 安全回归测试 | `pytest tests/test_p8_security.py` | 含 `test_security_headers_present`、`test_rate_limiter_blocks_after_limit`、`test_agent_endpoint_rate_limited` 均通过 | **PASS** |

## 2. 密钥扫描

| 检查项 | 方法 | 结果 | 状态 |
|---|---|---|---|
| Git 历史密钥扫描 | GitHub Actions `gitleaks-action@v2`（secret-scan job） | **success** | **PASS** |
| 工作区高置信密钥模式 | `rg` 扫描 `sk-`、`AKIA`、`ghp_`、`gho_`、`ghs_`、`xox[bap]-` 等 | 未发现 | **PASS** |
| `JWT_SECRET` 排查 | `git grep JWT_SECRET` | 仅出现在 `ci.yml`（测试密钥）、`conftest.py`（测试密钥）、`.env.example`（空值）、文档与配置校验逻辑 | **PASS** |
| `.env` 提交情况 | `git check-ignore backend/.env` + `git ls-files` | `backend/.env` 已被忽略且未跟踪 | **PASS** |
| `.gitignore` 覆盖 | 检查 `.env`、`*.db`、`bootstrap_admin*.txt`、`.venv`、`node_modules`、`frontend/dist` | 均已忽略 | **PASS** |

结论：**未发现真实 API Key、JWT Secret 或数据库文件进入 Git 历史或工作区。**

## 3. 依赖漏洞扫描

| 生态 | 命令 | 结果 | 状态 |
|---|---|---|---|
| 后端 Python | `pip-audit -r backend/requirements.txt --no-deps --disable-pip` | `No known vulnerabilities found` | **PASS** |
| 前端 Node | `npm audit --registry=https://registry.npmjs.org --audit-level=high` | `found 0 vulnerabilities` | **PASS** |

说明：默认 npmmirror 镜像不支持审计 API，故显式使用 `registry.npmjs.org`。

## 4. 默认管理员凭据检查

| 检查项 | 结果 | 状态 |
|---|---|---|
| 默认密码硬编码 | 未发现硬编码默认密码 | **PASS** |
| 空库启动引导 | 空 `ADMIN_INITIAL_PASSWORD` 触发生成一次性随机密码，写入 `backend/data/bootstrap_admin.txt`（已被 `.gitignore` 忽略） | **PASS** |
| 该文件未提交 | `bootstrap_admin*.txt` 在 `.gitignore` 中，未进入 Git | **PASS** |

## 5. 文件上传安全检查

| 检查项 | 实现位置 | 结果 | 状态 |
|---|---|---|---|
| 扩展名白名单 | `app/api/documents.py`（`SUPPORTED`）/ `ALLOWED_EXTENSIONS` | 仅放行 `txt,md,pdf,docx,html,htm` | **PASS** |
| 上传大小限制 | `settings.max_upload_bytes`（20 MB），读取 `max+1` 字节后判 413 | 正确 | **PASS** |
| 上传频率限制 | `upload_limiter` | 超限返回 429 | **PASS** |
| 文件名消毒 | `sanitize_filename()`：`Path().name` 取 basename + NFKC 归一化 + 去除控制/危险字符 + 长度截断 | 正确 | **PASS** |

## 6. 路径穿越与权限隔离检查

| 检查项 | 结果 | 状态 |
|---|---|---|
| 路径穿越防护 | 上传文件名经 `Path(file.filename).name` 取 basename，去除目录成分，禁止 `..` 越界写入 | **PASS** |
| 用户权限隔离 | 管理端点通过 `Depends(require_admin)` 鉴权；普通接口按用户/工作区范围隔离检索 | **PASS** |
| 安全响应头 | `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer` 等（`test_security_headers_present`） | **PASS** |
| 端点限流 | Agent 等敏感端点有限流（`test_agent_endpoint_rate_limited`） | **PASS** |

## 7. Git 与工作区安全

| 检查项 | 结果 | 状态 |
|---|---|---|
| 工作区干净 | `git status --short` 为空（无未提交/未跟踪残留） | **PASS** |
| 提交链完整 | 分支 20 个提交，P0–P10 链条完整，未丢弃提交 | **PASS** |
| main 未被直接开发 | 开发全部在 `feat/v2-p0-p10`，经 PR 合并；未强制覆盖 main、未 force push | **PASS** |
| 无真实密钥进入历史 | gitleaks 与模式扫描均未发现 | **PASS** |

## 8. 非阻断性提示

- 前端生产构建存在 chunk 体积提示（主包约 1.0 MB，gzip 后约 328 kB）：仅为构建优化建议，非安全或功能缺陷，**不阻断发布**。

## 9. 最终结论

安全审计各项 **PASS**，未发现密钥泄露、依赖漏洞、默认凭据风险、路径穿越或权限隔离缺失。
综合结论：**PASS**。
发布前仍需注意：真实模型能力因凭据缺失为 **BLOCKED**（见 `reports/REAL_PROVIDER_VERIFICATION.md`），
该限制属于功能验证范畴，不影响本次代码安全审计结论。
