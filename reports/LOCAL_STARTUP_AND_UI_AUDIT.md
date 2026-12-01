# 本地启动与界面验收报告（RAG Studio V2）

- 日期：2026-11-29
- 项目目录：`E:\RAG-Studio`
- 基线：GitHub `main` = `721bd03`
- 本地分支/HEAD：`feat/v2-p0-p10` @ `3cb4d6b`（工作树与 `main` 内容一致）
- 验收方式：Docker 编排启动 + 无头 Chrome（Playwright-core 驱动系统 Chrome）真实页面访问与操作
- 总体结论：**PARTIAL** —— 启动、健康、页面渲染与数据库均正常；聊天真实回答与部分任务书页面因凭据/无独立 UI 为 BLOCKED / NOT VERIFIED。

## 一、实际访问地址

| 入口 | 地址 | 说明 |
|---|---|---|
| 前端（生产，主入口） | http://localhost:18080/ | nginx 托管 SPA + `/api` 反代 |
| 后端（直连） | http://localhost:8000/ | 供健康检查与本地工具 |
| 健康接口 | http://localhost:18080/api/health | 经前端反代，等价后端 |

## 二、阶段一：启动前检查

| 检查项 | 结果 | 状态 |
|---|---|---|
| 当前分支 / HEAD | `feat/v2-p0-p10` @ `3cb4d6b` | **PASS** |
| HEAD 与 GitHub main 一致 | 本地工作树与 `main`（`721bd03`）内容一致；`3cb4d6b` 是 `main` 合并父提交之一 | **PASS** |
| Git 工作区 | `git status` 干净，无覆盖/丢弃 | **PASS** |
| Python 3.12 | 项目虚拟环境 `.venv` = Python 3.12.14（符合 3.12） | **PASS** |
| Node.js | v24.15.0，npm 11.12.1 | **PASS** |
| Docker | Server 29.7.2 | **PASS** |
| Docker Compose | v5.5.1 | **PASS** |
| SQLite 持久化 | `backend/data/app.db`，15 张表（users/documents/document_versions/chunks/graph_*/audit_events 等） | **PASS** |
| Milvus 持久化 | `backend/data/milvus.db/`，集合 `document_chunks`、`rag_chunks_v2`、`semantic_cache`、`semantic_cache_v2` | **PASS** |
| 端口占用 | 8000/18080 均由本项目自身容器占用，未影响其他项目 | **PASS** |
| .env 配置（脱敏） | `APP_ENV=development`；`JWT_SECRET` 已设置；`DASHSCOPE_API_KEY` **EMPTY**；`EMBEDDING_PROVIDER=local_hash`；`LLM_PROVIDER/RERANK_PROVIDER=dashscope` | **PASS**（无密钥输出） |

## 三、阶段二：启动项目

按现有 `docker-compose.yml` 架构启动，未重构。

| 项目 | 结果 | 状态 |
|---|---|---|
| 后端 FastAPI | `rag-studio-backend` `Up (healthy)` | **PASS** |
| 前端生产构建 | `rag-studio-frontend` `Up (healthy)` | **PASS** |
| 数据库/向量服务 | SQLite + Milvus Lite 均随后端就绪 | **PASS** |
| 前端反代后端 | `GET /api/health` 经 18080 返回 200 | **PASS** |
| 健康接口 | `GET /api/health` → 200，`{"status":"ok","version":"2.0.0",...}`，providers `real_external_configured=false` | **PASS** |

### 发现并修复的问题：前端镜像为旧构建

- 现象：`/admin` 页面只渲染 **3 个 tab**（使用统计/知识库文档/注册用户），与源码定义的 **6 个**（含监控指标/请求追踪/审计日志）不符。
- 定位：容器内 `AdminKbView` 分块仅含 3 个标签，而本地源码与 `frontend/dist` 构建产物含全部 6 个 → 运行的前端镜像落后于 HEAD。
- 处理：`docker compose build --no-cache frontend` 重建镜像后 `--force-recreate frontend`。**未改动任何代码、未提交、未改 Git、未动数据库/卷**。重建后 6 个 tab 全部正常渲染。

## 四、阶段三：浏览器验收

无头 Chrome 真实访问并操作。登录使用本地引导管理员（`bootstrap_admin.txt`，已被 gitignore）。

### 4.1 页面逐项结果（对照任务书 12 项）

| # | 任务书页面 | 实际映射 | 打开 | JS 错误 | API 错误 | 布局 | 可操作性 | 状态 |
|---|---|---|---|---|---|---|---|---|
| 1 | 首页 Dashboard | `/admin` →「使用统计」tab | 是 | 0 | 0 | 正常（统计卡片网格） | 可查看统计 | **PASS** |
| 2 | 登录和注册 | `/login`（登录/注册双 Tab） | 是 | 0 | 0 | 正常 | 可登录、可注册（含用户名查重、密码强度） | **PASS** |
| 3 | Knowledge Bases | `/admin` →「知识库文档」tab | 是 | 0 | 0 | 正常 | 可上传/搜索/删除/重建/版本管理 | **PASS** |
| 4 | Documents | `/admin` →「知识库文档」tab（文档列表+版本抽屉） | 是 | 0 | 0 | 正常 | 可查看版本、上传新版本、发布、重建索引 | **PASS** |
| 5 | Chunk Explorer | **无独立页面**；分块仅经检索测试台结果与文档版本间接查看 | — | — | — | — | 无专属 UI，无法独立浏览分块 | **NOT VERIFIED** |
| 6 | Retrieval Lab | `/tools` →「混合检索」模式 | 是 | 0 | 0 | 正常 | 真实执行检索，返回来源/分数/trace | **PASS** |
| 7 | Chat | `/chat` | 是 | 0 | 0 | 正常 | 检索与引用来源正常；**LLM 回答因无凭据失败** | **PARTIAL** |
| 8 | Agent Trace | `/tools` →「Agent 问答」模式 + `/admin`「请求追踪」tab | 是 | 0 | 0 | 正常 | Agent 检索/步骤可执行；真实 LLM 回答 BLOCKED | **PARTIAL** |
| 9 | Evaluation | **后端有 evaluation 服务**，但无 HTTP 路由、无前端页面 | — | — | — | — | 无 UI 可访问 | **NOT VERIFIED** |
| 10 | Models | **无前端页面、无 `/api/models` 路由** | — | — | — | — | 无 UI 可访问 | **NOT VERIFIED** |
| 11 | Observability | `/admin` →「监控指标」「请求追踪」「审计日志」三 tab | 是 | 0 | 0 | 正常 | 指标/Trace/审计日志可查看（均已加载真实数据） | **PASS** |
| 12 | Settings | **无独立设置页**；仅 Chat 内「修改密码」弹窗 | 部分 | 0 | 0 | — | 改密可用；无系统设置入口 | **PARTIAL** |

### 4.2 关键实测细节

- **登录**：管理员登录成功，跳转 `/admin`；登录页显示"后端已连接"。
- **Chat 问答（真实行为，未伪造）**：发送"退换货流程是怎样的"→ 正确返回**引用来源** `[1] p9_sample.txt (0.032786)`，但 LLM 生成显示**"出错了"**。这是因 `DASHSCOPE_API_KEY` 未配置导致的真实 **BLOCKED**，非前端故障，未用任何模拟回答填充。
- **检索测试台**：真实执行"退换货流程"→ 返回 `sources=1` 及分数、trace，功能正常。
- **Admin 数据**：注册用户 11、请求追踪 19、审计日志 50，均从后端真实加载。
- **控制台错误**：所有已访问页面 **JS 错误 0、API 请求错误 0**。

## 五、数据库状态

| 项目 | 结果 | 状态 |
|---|---|---|
| SQLite | 15 表，含用户/文档/版本/分块/图/审计等 | **PASS** |
| Milvus Lite | 4 集合，向量库可读可检索 | **PASS** |
| 运行态数据 | 卷 `rag-studio-data` 完整，未删除/未覆盖 | **PASS** |

## 六、尚未解决的问题

| # | 问题 | 说明 | 状态 |
|---|---|---|---|
| 1 | 真实 LLM 回答不可用 | `DASHSCOPE_API_KEY` 为空，Chat/Agent 的模型生成失败（页面显示"出错了"） | **BLOCKED** |
| 2 | Chunk Explorer 无独立页面 | 分块浏览无专属 UI，仅能通过检索结果/文档版本间接查看 | **NOT VERIFIED** |
| 3 | Evaluation 无 UI / 无 HTTP 路由 | 后端有评测服务但未暴露接口，前端无页面 | **NOT VERIFIED** |
| 4 | Models 配置无 UI / 无路由 | 无 `/api/models`，无模型配置页面 | **NOT VERIFIED** |
| 5 | Settings 无独立页面 | 仅 Chat 内改密弹窗，缺系统设置入口 | **PARTIAL** |

## 七、停止条件说明

- 未配置真实 API Key、未修改 GitHub main、未推送新提交、未删除数据库或 Docker Volume、未做大规模重构。
- 仅做了前端镜像的本地重建与容器重建（不改代码/不提交），以使运行态与 HEAD 一致。
- 服务保持运行，等待项目负责人检查页面。
