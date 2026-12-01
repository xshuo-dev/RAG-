# RAG Studio V2 — 问题登记（Issue Register）

- 审计时间：2026-11-30
- 级别定义：P0=阻断发布、P1=影响核心功能/体验、P2=体验/规范缺陷、P3=优化建议
- 每项含：编号、模块、文件、复现、影响、修复方案、是否需数据迁移、是否需真实调用

## P0 — 阻断级

### ISS-01 真实 LLM 凭据被拒（DashScope 401）
- **模块**：LLM Provider
- **文件**：`backend/app/services/llm.py`、`backend/.env`
- **复现**：`/api/chat`、`/api/agent/answer` 生成阶段；容器日志 httpx `POST .../compatible-mode/v1/chat/completions → 401 Unauthorized`
- **影响**：问答与 Agent 无法生成回答，核心功能不可用
- **修复方案**：核对 `DASHSCOPE_API_KEY` 有效性/余额/区域；确认 `LLM_BASE_URL` 与账号开通的模型权限
- **需数据迁移**：否
- **需真实调用**：是（修复后须真实最小调用验证）
- **状态**：**BLOCKED（外部依赖）**

### ISS-02 真实 Rerank 凭据被拒（DashScope 401）
- **模块**：Rerank Provider
- **文件**：`backend/app/services/rerank.py`、`backend/.env`
- **复现**：容器日志 httpx `POST .../text-rerank/text-rerank → 401 Unauthorized`
- **影响**：重排降级为 `fallback_lexical`，检索质量下降
- **修复方案**：同 ISS-01，核对 rerank 模型 `gte-rerank-v2` 权限与 Key
- **需数据迁移**：否
- **需真实调用**：是
- **状态**：**BLOCKED（外部依赖）**

## P1 — 核心功能/体验缺陷

### ISS-03 Chat 错误信息显示 `[object Object]`
- **模块**：前端 Chat
- **文件**：`frontend/src/views/ChatView.vue:93`
- **复现**：`/api/chat` SSE `error` 事件载荷为对象 `{code,message,status}`，前端直接 `${msg}` 拼接
- **影响**：用户看到无意义文本，无法理解错误原因
- **修复方案**：`onError` 改为读取 `msg.message`（或统一解包），SSE 侧也可固定为字符串
- **需数据迁移**：否
- **需真实调用**：否（契约缺陷，集成测试可验证）
- **状态**：**FAIL**

### ISS-04 Knowledge Base 无后端接口
- **模块**：后端 API
- **文件**：`backend/app/models/knowledge.py`（有表）/ 无 router
- **复现**：`/api/knowledge-bases`、`/api/knowledge_bases`、`/api/kb` 全部 404
- **影响**：知识库无法通过 API 管理（workspaces/knowledge_bases/members 有表无接口）
- **修复方案**：新增 KB CRUD router + schema，复用 `knowledge_scope`
- **需数据迁移**：否（表已存在）
- **需真实调用**：否
- **状态**：**MISSING**

### ISS-05 Evaluation 无 HTTP 路由
- **模块**：后端 API / 评估
- **文件**：`backend/app/evaluation/`（有服务）/ 无 router
- **复现**：`/api/evaluation`、`/api/evaluations` 404
- **影响**：评估能力无法通过 API 触发/查询
- **修复方案**：新增 evaluation router，接入 `evaluation.runner`
- **需数据迁移**：可能（评估结果存储）
- **需真实调用**：评估可离线/模拟，Judge 需真实调用
- **状态**：**MISSING**

### ISS-06 分块查询无接口（Chunk Explorer）
- **模块**：后端 API / 前端
- **文件**：`backend/app/models/knowledge.py`（chunks 表）/ 无 router；无前端页
- **复现**：`/api/chunks`、`/api/chunk-explorer` 404
- **影响**：无法查看/预览切块，调试与数据治理缺失
- **修复方案**：新增 chunks 查询接口 + Chunk Explorer 视图
- **需数据迁移**：否
- **需真实调用**：否
- **状态**：**MISSING**

## P2 — 体验/规范缺陷

### ISS-07 Models / Provider 无接口与页面
- **模块**：后端/前端
- **复现**：`/api/models`、`/api/provider` 404；无路由页
- **影响**：模型与 Provider 配置不可见不可管
- **修复方案**：新增 models/provider 只读或配置接口 + 页面
- **需数据迁移**：否
- **状态**：**MISSING**

### ISS-08 Settings 无接口与页面
- **模块**：后端/前端
- **复现**：`/api/settings` 404；无路由页
- **影响**：系统设置不可管
- **修复方案**：新增 settings 接口（注意脱敏，不回显密钥）+ 页面
- **需数据迁移**：否
- **状态**：**MISSING**

### ISS-09 Backup / Restore 无接口
- **模块**：后端
- **文件**：`docs/operations/BACKUP_RESTORE.md`（有文档）/ 无 router
- **复现**：`/api/backup` 404
- **影响**：备份恢复无法通过 API 执行（依赖 CLI/手工）
- **修复方案**：新增 backup/restore 接口，复用 BACKUP_DIR
- **需数据迁移**：否
- **状态**：**MISSING**

### ISS-10 SPA 无 404 / 兜底
- **模块**：前端路由
- **文件**：`frontend/src/router/index.js`、`frontend/nginx.conf`
- **复现**：访问未定义路由返回空白页（无 404 提示）
- **影响**：缺失页/错误路径无反馈，体验差
- **修复方案**：新增 catch-all 404 路由 + 兜底视图；确认 nginx try_files 行为
- **需数据迁移**：否
- **状态**：**PARTIAL（体验缺陷）**

### ISS-11 前端死代码客户端函数
- **模块**：前端
- **文件**：`frontend/src/api/documents.js`（analyzeDocument）、`frontend/src/api/observability.js`（fetchTraceDetail）
- **复现**：函数已定义但无任何视图调用
- **影响**：冗余，易误导（后端能力已存在但未接入 UI）
- **修复方案**：接入对应视图，或移除未用客户端
- **需数据迁移**：否
- **状态**：**PARTIAL（冗余）**

### ISS-12 loadtest 目录 ruff 违规
- **模块**：后端规范
- **文件**：`backend/loadtest/cleanup.py`、`locustfile.py`、`locustfile_retrieval.py` 等
- **复现**：`ruff check .` → 11 errors（UP009 冗余编码声明、F401 未用导入）
- **影响**：全量静态检查不通过，CI 可能失败
- **修复方案**：`ruff check --fix loadtest/`，或在 ruff 配置中明确范围
- **需数据迁移**：否
- **状态**：**FAIL（规范）**

## P3 — 优化建议

### ISS-13 前端单测覆盖较薄
- **模块**：前端测试
- **文件**：`frontend/src/utils/text.test.js`（仅 2 用例）
- **影响**：核心视图/契约缺单测
- **修复方案**：补充关键视图与 API 契约测试
- **状态**：**PARTIAL（覆盖建议）**

### ISS-14 主包体积偏大
- **模块**：前端构建
- **复现**：`vite build` 警告 index 主包 1015 kB
- **影响**：首屏体积偏大
- **修复方案**：代码分割、按需加载
- **状态**：**PARTIAL（优化建议）**

### ISS-15 OCR 能力未安装
- **模块**：文档解析
- **复现**：`/api/documents/capabilities` → ocr.available=false, status=BLOCKED
- **影响**：图片/扫描件无法 OCR
- **修复方案**：安装 OCR 适配器与本地语言数据
- **状态**：**BLOCKED（依赖未安装）**

## 汇总

| 级别 | 数量 | 状态分布 |
|---|---|---|
| P0 | 2 | BLOCKED（外部凭据） |
| P1 | 4 | FAIL(1) + MISSING(3) |
| P2 | 5 | MISSING(3) + PARTIAL(2) |
| P3 | 3 | PARTIAL(2) + BLOCKED(1) |
