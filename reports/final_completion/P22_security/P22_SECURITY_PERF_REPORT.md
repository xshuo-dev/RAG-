# P22 — 生产安全与性能复测（完成报告）

阶段分支：`feat/v2-completion-p22-security-perf`
基线提交：`c92927a`（P21）

## 目标
在隔离环境复测安全控制与性能基线，新增用户隔离/上传白名单/JWT 强度回归测试，
真实记录解析、嵌入、检索、并发性能；不触碰生产数据，不伪造指标。

## 安全审计矩阵

| 控制项 | 实现 | 状态 |
| --- | --- | --- |
| JWT 强度 | `Settings._check_jwt_secret`：生产环境要求 ≥32 位且拒绝占位值 | PASS（新增测试） |
| 认证 | Bearer JWT，`get_current_user` 校验用户存在 | PASS |
| RBAC | `require_admin` 对管理接口强制 admin | PASS |
| 用户数据隔离 | 会话读取/删除按 `user_id` 校验，越权返回 404 | PASS（新增 3 项测试） |
| 上传扩展名白名单 | `SUPPORTED` 允许列表，非白名单 400 | PASS（新增测试） |
| 上传大小限制 | `max_upload_bytes`（20MB），超限 413 | PASS |
| 上传限流 | `upload_limiter` 20/60s | PASS |
| 路径穿越 | `Path(filename).name` 取 basename；存储路径同样 basename | PASS（`sanitize_filename` 测试） |
| SQL 注入 | SQLAlchemy ORM 参数化查询 | PASS（代码审计） |
| XSS | 前端 Vue 转义 + JSON 响应 + 安全响应头 | PASS |
| CSRF | 使用 Bearer Token（非 Cookie 会话） | PASS（设计上不适用） |
| SSRF | 外部 URL 由配置固定，不接受用户输入 | PASS |
| 安全响应头 | nosniff / DENY / no-referrer / XSS-Protection | PASS（线上实测） |
| 默认管理员口令 | 空库生成随机口令，禁止弱口令 | PASS（既有测试） |
| 密钥入库 | `.env` 被 gitignore；工作区与 Git 历史 `sk-` 扫描为空 | PASS |
| 日志脱敏 | JSON 日志仅记录白名单字段，关闭 uvicorn access 日志 | PARTIAL（无通用密钥掩码过滤器） |
| 依赖漏洞 | pip-audit | PASS（requirements.txt 与过滤后 lock 均无已知漏洞） |

## 依赖漏洞扫描

- `pip-audit -r requirements.txt` → **No known vulnerabilities found**。
- `pip-audit -r requirements.lock.txt` → **BLOCKED**：lock 含 Windows 专用
  `pywin32==312`，Linux 无法解析。
- 过滤 `pywin32/pywinpty/colorama` 后的 lock → **No known vulnerabilities found**。
- `npm audit` → **BLOCKED**：当前 npm 镜像未实现 `/-/npm/v1/security/*` 端点。

证据：`reports/final_completion/P22_security/evidence/pip_audit_lock.txt`。

## 性能基线（隔离环境真实测量）

环境：容器 `rag-dev`，隔离 Milvus `/tmp/p22_perf.db`，嵌入 `local_hash:v1:1024`，
样本 4 篇 / 17 chunks。原始数据：`evidence/p22_perf_result.json`。

| 项目 | 指标 |
| --- | --- |
| 解析+分块 | 643.7 chunks/s，52,215 chars/s |
| 本地嵌入 | 2,153.5 texts/s（1024 维） |
| dense 检索 | mean 3.83ms / p95 3.97ms |
| sparse 检索 | mean 2.27ms / p95 2.66ms |
| hybrid 检索 | mean 6.08ms / p95 6.53ms |
| weighted 检索 | mean 6.48ms / p95 7.12ms |
| hybrid_rerank | mean 153.27ms / p95 171.38ms |
| 检索错误数 | 0 |
| 并发嵌入（4 线程×20 次） | 3,032 texts/s |

观察：`hybrid_rerank` 明显偏慢，原因是当前 `RERANK_PROVIDER=dashscope` 但凭据无效，
每条查询都发起一次失败外部调用后再降级 lexical。有效凭据或改用 `lexical`
可消除该额外往返；建议后续加入鉴权失败熔断（记录为改进项，本阶段不改行为）。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| P22 安全测试 | `pytest tests/test_p22_security.py -q` | PASS（6 passed） |
| 后端全量测试 | `python -m pytest -q` | PASS（183 passed, 6 warnings） |
| 后端 Ruff | `ruff check app tests` | PASS |
| 依赖漏洞 | `pip-audit` | PASS（requirements.txt） |
| 线上健康 | `GET /api/health` | PASS（HTTP 200 + 安全头） |
| Docker | `rag-studio-backend` / `rag-studio-frontend` | PASS（healthy） |

## 能力状态

| 项目 | 状态 |
| --- | --- |
| 认证/RBAC/用户隔离 | PASS |
| 上传校验/路径穿越 | PASS |
| 密钥与依赖安全 | PASS |
| 日志通用脱敏 | PARTIAL |
| 隔离性能基线 | PASS |
| npm 依赖审计 | BLOCKED（镜像端点缺失） |
| 真实模型性能 | BLOCKED（凭据无效） |

## 结论
P22 完成：核心安全控制复测通过并补充用户隔离/上传白名单/JWT 强度测试；
隔离性能基线真实可复现。日志通用脱敏为 PARTIAL，npm 审计与真实模型性能受外部
条件限制为 BLOCKED，均未计入 PASS。
