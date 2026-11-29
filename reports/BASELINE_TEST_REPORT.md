# RAG Studio 基线验证报告

- 验证日期：2026-11-27
- 验证目录：`E:\RAG-Studio`
- 源码 HEAD：`cf951c3255f60f9dbf6505f2021a8cb70d50c3db`
- 验证原则：真实执行与 Mock 单元测试分开记录；没有凭据的能力统一标记 **BLOCKED**

## 1. 验证结论

| 验证域 | 状态 | 结论 |
|---|---|---|
| 后端依赖恢复 | **PASS** | Python 3.12.14 隔离环境安装成功，`pip check` 无损坏依赖 |
| 前端依赖恢复 | **PASS** | Node 24.15.0 + npm 11.12.1，`npm ci` 成功 |
| 后端单元测试 | **PASS** | 33/33 通过 |
| 前端生产构建 | **PASS** | Vite 构建成功 |
| 后端启动 | **PASS** | Uvicorn 启动、SQLite/Milvus 初始化及健康接口成功 |
| 前端启动与代理 | **PASS** | Vite 页面 200，`/api/health` 代理成功 |
| 本地向量检索 | **PASS** | Milvus Lite 稠密 + BM25 + RRF 冒烟成功 |
| 真实 Embedding/Rerank/LLM | **BLOCKED** | 无可用的 API Key 与 Base URL |
| 真实 SSE 问答/文档入库 | **BLOCKED** | 依赖真实 Embedding/Rerank/LLM |
| 历史 100 并发压测 | **NOT VERIFIED** | 仅存在历史结果，本次未复跑 |
| 前端依赖安全 | **FAIL** | 3 个 high 级漏洞 |

总体基线状态：**PARTIAL**。本地基础设施和应用骨架可运行；真实模型链路与生产级质量门禁未完成。

## 2. 验证环境

| 项目 | 值 | 状态 |
|---|---|---|
| 操作系统 | Windows，PowerShell | **PASS** |
| 系统 Python | 3.13.0 | **PASS** |
| 隔离后端 Python | 3.12.14 | **PASS** |
| Python venv | `E:\RAG-Studio\.venv` | **PASS** |
| Node.js | 24.15.0 | **PASS** |
| npm | 11.12.1 | **PASS** |
| 前端依赖目录 | `E:\RAG-Studio\frontend\node_modules` | **PASS** |
| API 凭据 | 环境变量与 `backend/.env` 均不存在 | **BLOCKED** |
| JWT 运行时密钥 | 仅注入本次进程的临时随机测试值 | **PASS** |

说明：临时 `JWT_SECRET` 未写入仓库、`.env` 或报告，不属于生产密钥。

## 3. 依赖安装

### 3.1 后端

| 步骤 | 状态 | 结果 |
|---|---|---|
| 创建解释器隔离环境 | **PASS** | Python 3.12.14 venv 创建成功 |
| 首次从本机默认镜像安装 | **FAIL** | 默认清华镜像返回 `No matching distribution found for fastapi` |
| 改用官方 PyPI 安装 | **PASS** | `requirements.txt` 全部安装成功 |
| `pip check` | **PASS** | `No broken requirements found.` |
| 测试工具安装 | **PASS** | pytest 9.2.0、locust 2.47.0 安装成功 |

关键后端版本：

| 包 | 本次解析版本 | 状态 |
|---|---|---|
| FastAPI | 0.165.0 | **PASS** |
| Pydantic | 2.14.4 | **PASS** |
| SQLAlchemy | 2.1.9 | **PASS** |
| httpx | 0.29.0 | **PASS** |
| PyMilvus | 3.0.3 | **PASS** |
| Milvus Lite | 3.2.2 | **PASS** |

**FAIL**：仓库没有锁定上述版本；未来重新安装可能解析到不同版本。

### 3.2 前端

| 步骤 | 状态 | 结果 |
|---|---|---|
| `npm ci` | **PASS** | `added 118 packages in 1m` |
| 锁文件一致性 | **PASS** | `package-lock.json` 可用于可重复安装 |
| 生产依赖漏洞审计 | **FAIL** | 3 个 high：`vite`、`follow-redirects`、`source-map-js` |

`npm audit --registry=https://registry.npmjs.org --omit=dev` 返回：

```text
high: 3
critical: 0
total: 3
```

本阶段未执行自动修复，以避免超出“只恢复与审计”的任务边界。

## 4. 后端测试

### 4.1 最终结果

```text
.................................                                        [100%]
33 passed in 5.05s
```

| 测试文件 | 覆盖范围 | 状态 |
|---|---|---|
| `test_auth.py` | 注册、登录、改密、当前用户 | **PASS** |
| `test_config.py` | SQLite/Milvus/上传路径解析 | **PASS** |
| `test_document_service.py` | 文档入库编排与删除 | **PASS** |
| `test_loader.py` | 文本读取与切分 | **PASS** |
| `test_rag_service.py` | 检索编排、去重、Prompt 组装 | **PASS** |
| `test_rate_limit.py` | 滑动窗口限流 | **PASS** |
| `test_security.py` | bcrypt 与 JWT | **PASS** |

### 4.2 首次运行异常说明

首次执行结果为 26 PASS / 7 ERROR。7 个错误全部是 pytest 尝试访问：

```text
C:\Users\24866\AppData\Local\Temp\pytest-of-24866
```

时发生 Windows `PermissionError`。改用仓库内隔离目录后 33/33 PASS，故代码断言本身无失败。

### 4.3 Mock 边界

**PARTIAL**：现有测试大量使用 `MagicMock` / `monkeypatch`，只证明业务编排和纯逻辑。以下能力没有被测试证明：

- 真实 DashScope Embedding。
- 真实 Rerank 排序质量。
- 真实 LLM 流式返回。
- 真实 `POST /api/chat` SSE 端到端。
- 真实文档上传并经外部 Embedding 入库。
- FastAPI 路由级集成与权限组合。
- 前端交互、路由和 SSE 解析。

本次没有把 Mock 测试结果当作真实模型调用结果。

## 5. 前端构建

```text
vite v8.2.2 building client environment for production...
✓ 1661 modules transformed.
✓ built in 926ms
```

| 检查项 | 状态 | 说明 |
|---|---|---|
| 生产构建 | **PASS** | 退出码 0 |
| 路由页面打包 | **PASS** | Login、Chat、Admin 均有 chunk |
| Chunk 大小告警 | **PARTIAL** | 主 JS chunk 862.45 kB，gzip 273.64 kB，Vite 提示超过 500 kB |
| 前端测试脚本 | **FAIL** | 不存在 test/lint/typecheck 脚本 |

## 6. 后端运行验证

启动命令：

```powershell
$env:JWT_SECRET='<ephemeral-local-test-secret>'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| 检查项 | 状态 | 实际结果 |
|---|---|---|
| Uvicorn 启动 | **PASS** | Application startup complete |
| `/api/health` | **PASS** | `{"status":"ok","app":"rag-knowledge-base","version":"0.2.0"}` |
| 管理员登录 | **PASS** | `admin` / role `admin` / token present |
| `/api/stats` | **PASS** | 1 个预置管理员，其余计数为 0 |
| `/api/documents` | **PASS** | 空列表，`total=0` |
| SQLite 文件 | **PASS** | `backend/data/app.db` 已创建 |
| SQLite 表 | **PASS** | `users`、`documents`、`conversations`、`messages` |
| Milvus 文件 | **PASS** | `backend/data/milvus.db` 已创建 |
| Milvus Collections | **PASS** | `document_chunks`、`semantic_cache` |
| 默认管理员密码 | **FAIL** | `admin/123456` 登录成功，说明默认弱口令仍生效 |

验证结束后已停止后端进程。

## 7. 前端运行验证

启动命令：

```powershell
npm run dev -- --host 127.0.0.1 --port 5173
```

| 检查项 | 状态 | 实际结果 |
|---|---|---|
| Vite 启动 | **PASS** | `ready in 438 ms` |
| 首页 HTTP | **PASS** | 200，存在 `<div id="app">` |
| `/api/health` 代理 | **PASS** | 返回后端健康 JSON |

验证结束后已停止前端进程。

## 8. Milvus Lite 本地检索

执行：

```powershell
.\.venv\Scripts\python.exe scripts\check_milvus.py
```

| 检查项 | 状态 | 实际结果 |
|---|---|---|
| 连接 Milvus Lite | **PASS** | 成功连接 `backend/data/milvus.db` |
| jieba 中文分析器 | **PASS** | 分词词典加载成功 |
| 插入测试文档 | **PASS** | 4 条 |
| 稠密向量检索 | **PASS** | 返回结果 |
| BM25 稀疏检索 | **PASS** | 返回结果 |
| RRF 融合 | **PASS** | 混合检索返回排序结果 |
| 清理冒烟 Collection | **PASS** | 仅删除脚本自建 `smoke_test` |

该验证使用随机稠密向量，仅证明向量库和混合检索机制可用，不证明 Embedding 语义质量。

## 9. 文档解析验证

| 格式 | 状态 | 实际结果 |
|---|---|---|
| TXT | **PASS** | UTF-8/GBK 单元测试通过 |
| Markdown | **PARTIAL** | 与 TXT 共用读取路径，未另设 Markdown 结构解析 |
| DOCX 段落 | **PASS** | 冒烟文本命中 |
| DOCX 表格 | **PASS** | 冒烟单元格文本命中 |
| PDF | **PARTIAL** | 空 PDF 可解析且不抛异常；未验证真实文本型/扫描型 PDF |
| OCR | **FAIL** | 未实现 |
| 版面/表格语义 | **FAIL** | 未实现 |

## 10. 真实模型链路

| 能力 | 状态 | 阻塞原因 |
|---|---|---|
| Embedding `text-embedding-v4` | **BLOCKED** | `DASHSCOPE_API_KEY` 与 `LLM_BASE_URL` 缺失 |
| Rerank `gte-rerank-v2` | **BLOCKED** | API Key 与 `DASHSCOPE_BASE_URL` 缺失 |
| LLM `qwen-plus` | **BLOCKED** | API Key 与 `LLM_BASE_URL` 缺失 |
| `/api/chat` 真实 SSE | **BLOCKED** | 依赖上述三项 |
| 文档上传真实入库 | **BLOCKED** | 依赖真实 Embedding |
| RAG 检索质量评测 | **BLOCKED** | 依赖真实 Embedding 与 Rerank |

未使用 Mock 响应冒充真实模型调用，也未输出伪造的模型回答。

## 11. 压测基线

| 项目 | 状态 | 结论 |
|---|---|---|
| `locustfile.py` | **PASS** | 文件存在，包含登录、SSE 问答、会话列表场景 |
| `prepare.py` | **PARTIAL** | 可生成账号与问题，但依赖运行中的后端 |
| 历史 CSV/报告 | **NOT VERIFIED** | 本次未校验采样真实性、运行环境和可重复性 |
| `cleanup.py` | **FAIL** | 写死 `F:\langchainRAG项目\backend\data\app.db`，且 SQL 清理逻辑不正确 |
| 100 并发复现 | **NOT VERIFIED** | 无真实模型凭据，且复跑会产生外部费用 |

因此，仓库中的“100 用户可稳定支撑”结论在本阶段不能作为已验证基线。

## 12. 本次未写入的内容

| 项目 | 状态 | 说明 |
|---|---|---|
| 真实 API Key | **PASS** | 未写入任何文件或 Git |
| `.env` | **PASS** | 未创建，避免留下隐式环境依赖 |
| 数据库替换 | **PASS** | 未执行 |
| 业务代码修改 | **PASS** | 未执行 |
| 历史目录删除 | **PASS** | 未执行 |

## 13. 最终判定

- 非模型本地基线：**PASS**（依赖、测试、构建、启动、健康检查、SQLite、Milvus Lite）。
- 真实 RAG 链路：**BLOCKED**（缺少外部凭据）。
- 历史压测结论：**NOT VERIFIED**。
- 专业级系统成熟度：**FAIL**（测试、安全、可观测、部署与高级检索能力不足）。

建议在下一阶段授权后，先修复 P0 可复现与安全基线，再进入功能升级。
