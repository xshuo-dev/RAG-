# P0 验收报告：工程治理与安全基线

- 日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 起始基线：`df4b561`（保留 `d12357a` 与全部历史）
- 数据库备份：`E:\RAG-Studio-Backups\20261127-pre-v2\`
- 真实模型：**BLOCKED**（无凭据/预算）

## 1. 实施结果

| 项目 | 状态 | 证据 |
|---|---|---|
| 配置模板与 JWT 强校验 | **PASS** | `backend/.env.example`、真实启动成功 |
| Python 直接依赖固定与完整锁文件 | **PASS** | `requirements.txt`、`requirements.lock.txt`、`pip check` |
| 前端高危依赖处置 | **PASS** | `npm audit` 0 vulnerabilities；Vite 8.4.0 |
| 可移植启动脚本 | **PASS** | 无个人绝对路径；PowerShell 后端/前端启动验证 |
| 管理员安全初始化 | **PASS** | 空库随机口令测试；现有弱口令已轮换 |
| 测试临时目录固定 | **PASS** | `--basetemp=.pytest_runtime` |
| API/SSE 契约测试 | **PASS** | TestClient + 受控 provider，`EV-S` |
| 压测清理脚本 | **PASS** | 显式 `--db`、默认 dry-run、临时库测试 |
| CI 基线 | **PASS** | 后端测试/Ruff、前端 lint/test/build/audit、secret scan |
| 真实 LLM/Embedding/Rerank | **BLOCKED** | 无 `DASHSCOPE_API_KEY` |

## 2. 实际验证命令与结果

| 命令 | 结果 |
|---|---|
| `..\\.venv\\Scripts\\python.exe -m pytest -q` | **PASS**，42 passed |
| `..\\.venv\\Scripts\\python.exe -m ruff check app tests` | **PASS** |
| `python -m pip check` | **PASS**，No broken requirements |
| `npm run lint` | **PASS**，0 errors / 0 warnings |
| `npm test` | **PASS**，2 tests |
| `npm run build` | **PASS** |
| `npm audit --audit-level=high` | **PASS**，0 vulnerabilities |
| `GET /api/health` | **PASS**，HTTP 200，version `2.0.0` |
| 旧 `admin/123456` 登录 | **PASS（已失效）**，HTTP 401 |
| 轮换后管理员登录 | **PASS**，HTTP 200，role=admin |
| `GET http://127.0.0.1:5173/api/health` | **PASS**，HTTP 200 |

证据级别：

- 后端单元测试：`EV-M`
- API/SSE 契约：`EV-S`
- SQLite、Milvus Lite、文件系统、本地进程：`EV-I`
- 真实供应商调用：`EV-R` = **BLOCKED**

## 3. 安全变更

| 变更 | 状态 |
|---|---|
| 删除固定 `admin/123456` 初始化路径 | **PASS** |
| 空库生成一次性随机管理员口令 | **PASS** |
| 轮换现有弱密码 | **PASS**；一次性凭据在 Git 外备份目录 |
| JWT 密钥至少 32 位，测试环境显式隔离 | **PASS** |
| SQLite WAL、外键、busy timeout | **PASS** |
| 上传上限配置入口 | **PASS**（强校验在 P1 实施） |
| 密钥/数据库/一次性口令不进入 Git | **PASS** |

## 4. 未完成与阻塞

| 项目 | 状态 | 原因 |
|---|---|---|
| 真实 Embedding | **BLOCKED** | 无 DashScope 凭据 |
| 真实 Rerank | **BLOCKED** | 无 DashScope 凭据 |
| 真实 LLM/SSE | **BLOCKED** | 无 DashScope 凭据与调用预算 |
| 生产容量结论 | **NOT VERIFIED** | 历史压测未复跑，不能用历史数据代替 |
| Windows `start.bat` 交互窗口全流程 | **NOT VERIFIED** | 自动化环境无法交互点击；等效 PowerShell 脚本已实测 |

## 5. 回滚点

- 代码回滚点：P0 实施前提交 `df4b561`
- 数据库回滚点：`E:\RAG-Studio-Backups\20261127-pre-v2\app.db`
- Milvus 回滚点：`E:\RAG-Studio-Backups\20261127-pre-v2\milvus.db\`
- 前端依赖回滚：恢复 P0 前 `package.json` 与 `package-lock.json`

## 6. P0 结论

**PASS**：工程基线、安全默认、依赖锁定、测试入口、契约测试与 CI 已实施并通过本地验证。

**BLOCKED**：真实模型链路无凭据，不能计入通过。

**NOT VERIFIED**：交互式 `start.bat` 全流程与生产容量未验证。
