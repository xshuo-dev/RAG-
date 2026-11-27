# RAG Studio 恢复与完整性审计

- 审计日期：2026-11-27
- 审计对象：`E:\RAG-Studio`
- 源码来源：`https://github.com/xshuo-dev/RAG-.git`
- 审计范围：本地残留、源码基线、必需文件、运行依赖、安全与测试基础
- 约束执行：只读扫描原有磁盘内容；仅在目标目录确认为空后克隆；未删除旧目录、未替换数据库、未改变业务代码

## 1. 总体结论

| 项目 | 状态 | 结论 |
|---|---|---|
| 本地残留处理 | **PASS** | 未发现可冲突的原始项目目录；目标目录为空且非 Git 仓库，克隆未覆盖任何内容 |
| 源码恢复 | **PASS** | 已克隆 `main` 分支，HEAD 为 `cf951c3255f60f9dbf6505f2021a8cb70d50c3db`，工作区干净 |
| 基础运行链路 | **PARTIAL** | SQLite、Milvus Lite、FastAPI、Vue3、健康接口、登录与前端构建可运行 |
| 真实模型链路 | **BLOCKED** | 未提供 DashScope API Key、LLM Base URL 与 DashScope Base URL |
| 生产化完整性 | **FAIL** | 缺少可复现依赖锁定、配置模板、迁移体系、可观测性、部署与若干安全控制 |
| 历史压测结论 | **NOT VERIFIED** | 仓库包含压测产物，但本次无真实凭据且清理脚本不可直接运行，未复现历史数据 |

## 2. 本地残留检查

| 检查项 | 状态 | 证据 |
|---|---|---|
| `E:\RAG-` | **PASS** | 根目录不存在该目录 |
| `E:\RAG-Studio` | **PASS** | 克隆前存在，但为空目录且不是 Git 仓库，无内容可覆盖 |
| RAG 相关备份 | **PASS** | `E:\` 深度 0-4 的严格命名扫描及回收站深度 5 扫描未发现其他 RAG 项目/备份 |
| 更深的非标准目录 | **NOT VERIFIED** | 本次未对 `E:\` 全部深度进行逐目录无遗漏扫描；已覆盖常规项目深度和回收站 |
| 原有目录删除/覆盖 | **PASS** | 未执行删除、移动或覆盖操作 |

补充事实：

- `E:\` 顶层存在多个无关备份目录，例如 `DSH-Backup`、`OpenDraft-Backup-20261106`、`Shuoyueji-Backup`，未发现其中包含 RAG 项目远端。
- `E:\新建文件夹` 为空。
- 扫描时遇到系统或权限目录采取跳过策略；未修改权限。

## 3. Git 基线

| 项目 | 状态 | 值 |
|---|---|---|
| Remote origin | **PASS** | `https://github.com/xshuo-dev/RAG-.git` |
| 默认分支 | **PASS** | `main`，远端 HEAD 指向 `origin/main` |
| HEAD commit | **PASS** | `cf951c3255f60f9dbf6505f2021a8cb70d50c3db` |
| HEAD 时间 | **PASS** | `2026-09-01T20:30:21+08:00` |
| 提交总数 | **PASS** | 3 |
| 标签 | **PASS** | 无 Git tag |
| 工作区状态 | **PASS** | 克隆后 `## main...origin/main`，无修改 |
| 跟踪文件数 | **PASS** | 94 |
| 磁盘文件数（不含 `.git`） | **PASS** | 94 |

## 4. 目录与文件完整性

| 目录/文件 | 状态 | 说明 |
|---|---|---|
| `backend/` | **PASS** | FastAPI 应用、模型、Schema、服务、脚本、测试、压测数据齐全 |
| `frontend/` | **PASS** | Vue 3 + Vite 应用、路由、状态、API 封装、页面齐全 |
| `backend/tests/` | **PASS** | 8 个测试文件，共 33 个测试函数 |
| `backend/loadtest/` | **PARTIAL** | Locust 脚本、数据准备和历史结果存在；清理脚本写死旧路径 |
| `backend/data/samples/` | **PASS** | 4 个中文样例知识文档 |
| `reports/` | **PASS** | 本次审计新增 |
| `docs/architecture/`、`docs/roadmap/` | **PASS** | 本次目标架构与路线图新增 |
| 根 README | **PARTIAL** | 仅有概念介绍，没有安装、配置、启动、测试和密钥说明 |
| `.env.example` | **FAIL** | 不存在 |

## 5. 核心能力审计

| 能力 | 代码存在性 | 本地验证 | 综合状态 | 说明 |
|---|---|---|---|---|
| FastAPI 后端 | 是 | 启动成功 | **PASS** | `/api/health` 返回 200；应用版本 0.2.0 |
| Vue 3 前端 | 是 | 构建、开发服务器成功 | **PASS** | Vite 页面返回 200，代理健康接口成功 |
| SQLite | 是 | 自动建库成功 | **PASS** | 生成 `backend/data/app.db`，表 `users/documents/conversations/messages` |
| Milvus Lite | 是 | 建库与混合检索成功 | **PASS** | 生成 `backend/data/milvus.db`；`document_chunks`、`semantic_cache` 存在 |
| Embedding | 是 | 未调用真实模型 | **BLOCKED** | `text-embedding-v4` 逻辑存在，缺少凭据 |
| Rerank | 是 | 未调用真实模型 | **BLOCKED** | `gte-rerank-v2` 逻辑存在，缺少凭据 |
| LLM | 是 | 未调用真实模型 | **BLOCKED** | `qwen-plus` 流式逻辑存在，缺少凭据 |
| 文档解析 | 是 | TXT/DOCX/空 PDF 冒烟通过 | **PARTIAL** | PDF 仅验证空页不抛错；无 OCR、版式、表格语义抽取 |
| 用户认证 | 是 | 管理员登录成功 | **PARTIAL** | bcrypt + JWT + admin 鉴权可用；默认管理员密码和令牌治理不足 |
| 多轮对话 | 是 | 未完成真实端到端 | **PARTIAL** | 历史消息截取与拼装逻辑存在；模型调用被凭据阻塞 |
| SSE | 是 | 未完成真实流式验证 | **PARTIAL** | 后端事件流与前端解析器均存在；缺少无凭据条件下的集成测试 |
| 后端测试 | 是 | 33/33 通过 | **PASS** | 测试主要使用 Mock，不构成真实模型验证 |
| 前端测试 | 否 | 无测试脚本 | **FAIL** | `package.json` 仅有 dev/build/preview |
| 压测脚本 | 是 | 未复跑 | **PARTIAL** | Locust 与报告存在；`cleanup.py` 不可移植 |

## 6. 运行必需文件与配置

| 项目 | 状态 | 证据 |
|---|---|---|
| `backend/requirements.txt` | **PASS** | 从官方 PyPI 可安装 |
| 依赖版本可复现性 | **FAIL** | Python 依赖未锁定版本，也未使用 lock file |
| 测试/压测依赖声明 | **FAIL** | `pytest`、`locust` 未出现在 requirements 中 |
| `frontend/package.json` | **PASS** | 包含构建和开发脚本 |
| `frontend/package-lock.json` | **PASS** | `npm ci` 成功，安装 118 个包 |
| `.gitignore` | **PASS** | 忽略 `.env`、数据库、上传目录、Milvus、node_modules、dist |
| `backend/.env` | **FAIL** | 不存在，JWT 配置校验会导致应用默认无法导入 |
| `start.bat` | **FAIL** | 第 8 行写死个人 Python 路径，当前机器上不可用 |
| 手动启动命令 | **PASS** | 注入临时 `JWT_SECRET` 后后端/前端均可启动 |
| SQLite 目录/文件 | **PASS** | 启动时自动创建 |
| Milvus 目录/文件 | **PASS** | 启动时自动创建 |
| 上传目录 | **PASS** | 首次上传时自动创建；本次未做真实上传 |
| 数据库迁移 | **FAIL** | 仅使用 `Base.metadata.create_all`，无 Alembic |

## 7. 安全审计

| 检查项 | 状态 | 结论 |
|---|---|---|
| 仓库内真实 API Key | **PASS** | 未发现已提交的真实密钥 |
| JWT 占位密钥启动保护 | **PASS** | 默认 `change-me`、空值或少于 32 位时拒绝启动 |
| 密码哈希 | **PASS** | 使用 bcrypt |
| 默认管理员密码 | **FAIL** | 默认 `admin/123456` 被配置、启动脚本和说明暴露 |
| CORS | **PASS** | 仅允许两个本地开发源 |
| 上传文件大小限制 | **FAIL** | 上传接口读取完整文件，无大小与配额上限 |
| 注册接口滥用防护 | **FAIL** | 注册和用户名检查无独立限流 |
| 登录暴力破解防护 | **FAIL** | 无失败次数锁定、退避或审计 |
| 令牌吊销/刷新 | **FAIL** | 仅 12 小时访问令牌，无刷新与撤销机制 |
| 审计日志 | **FAIL** | 无登录、上传、删除、问答的管理审计流水 |
| Prompt Injection 防护 | **FAIL** | 仅依赖系统提示词，无输入输出策略与检索内容隔离 |
| 前端依赖漏洞 | **FAIL** | `npm audit` 报告 3 个 high：`vite`、`follow-redirects`、`source-map-js` |

## 8. 关键缺陷与风险

| 优先级 | 状态 | 问题 |
|---|---|---|
| P0 | **FAIL** | 缺少 `.env`/`.env.example`，安全配置无法按文档恢复 |
| P0 | **FAIL** | `start.bat` 写死个人绝对路径，不能作为可移植启动入口 |
| P0 | **FAIL** | 真实 Embedding/LLM/Rerank 因凭据缺失不可验证 |
| P1 | **FAIL** | `backend/loadtest/cleanup.py` 写死 `F:\langchainRAG项目\backend\data\app.db`，且使用不可靠的 `executemany` 执行 SELECT |
| P1 | **FAIL** | Python 依赖无版本锁定，测试/压测依赖未声明 |
| P1 | **FAIL** | 无前端自动化测试、无 API/SSE 集成测试 |
| P1 | **FAIL** | 无迁移、结构化日志、指标、追踪和告警 |
| P1 | **FAIL** | 默认管理员密码和前端依赖高危漏洞 |
| P2 | **FAIL** | 文档智能仅支持基础文本抽取，缺少 OCR、版面、表格语义、版本与血缘 |
| P2 | **FAIL** | 无 Agentic RAG、Graph RAG 和答案级 RAG 评测 |

## 9. 本次允许与禁止事项核验

| 约束 | 状态 | 说明 |
|---|---|---|
| 不删除旧文件 | **PASS** | 未删除仓库或磁盘旧内容 |
| 不替换数据库 | **PASS** | 仅使用应用自动创建的 SQLite/Milvus Lite |
| 不改变现有业务流程 | **PASS** | 未修改任何业务源码 |
| 不写入真实 API Key | **PASS** | 仅使用本地临时 `JWT_SECRET` 环境变量启动 |
| 不大规模重构 | **PASS** | 本阶段只新增报告与架构文档 |

## 10. 基线判定

**PARTIAL**：当前仓库可作为后续升级的代码基线，本地非模型链路已恢复并可运行。

**BLOCKED**：Embedding、Rerank、LLM、真实 SSE 问答、真实文档入库和历史压测数据均不能在无凭据条件下确认。

**FAIL**：当前状态尚不满足专业级 RAG 系统的可复现、安全、可观测、可部署和可评测要求。

在获得下一阶段开发授权前，不应开始数据库替换、大规模重构或业务行为变更。
