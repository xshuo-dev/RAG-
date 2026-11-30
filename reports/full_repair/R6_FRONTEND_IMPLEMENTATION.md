# R6 — 前端 11 个产品页面与设计系统实现报告

- 状态：**PASS**
- 提交：`c7f3967` feat(v2): add R6 product workbench pages and design system
- 分支：`feat/v2-full-product-repair`

## 统一设计系统

建立 `src/style.css` 设计系统，统一颜色 Token、字体层级、间距、圆角、按钮、输入框、表格、卡片、弹窗、通知、加载 / 空 / 错误状态。整体风格为专业、现代、简洁的 AI / RAG SaaS 管理工作台。

## 公共组件

- `RsState.vue`：统一的加载 / 空 / 错误状态。
- `StatusTag.vue`：统一状态标签映射。
- `AppShell.vue`：左侧主导航 + 顶部标题与用户区 + 主内容区。

## 路由

`src/router/index.js` 定义 11 个业务路由，`App.vue` 套用 `AppShell`（登录 / 404 除外），保留登录守卫与角色校验。

## 11 个业务页面

| 页面 | 路由 | 实现要点 |
| --- | --- | --- |
| Dashboard | `/dashboard` | 真实统计概览（知识库/文档/用户/会话/指标），无硬编码 |
| Knowledge Bases | `/knowledge-bases` | 列表、搜索、创建、编辑、删除、详情、文档、索引状态 |
| Documents | `/documents` | 上传、校验、列表、搜索筛选、详情、解析状态、分块数、重试、删除 |
| Chunk Explorer | `/chunks` | Chunk 列表、原文预览、内容、文档关联、元数据、分页、搜索、筛选 |
| Retrieval Lab | `/retrieval` | 查询、知识库选择、Top-K、Rerank 保留数、执行检索、来源展示 |
| Chat | `/chat` | 会话、流式回答、引用、错误提示、重试、历史（既有页面） |
| Agent Trace | `/agent-trace` | Trace 列表与详情、步骤、工具调用、降级标记 |
| Evaluation | `/evaluation` | 数据集、样本、任务、启动、进度、指标、结果、历史 |
| Models | `/models` | Provider 状态、模型目录、连接测试、配置状态，不展示密钥 |
| Observability | `/observability` | Metrics、Traces、Audit Logs、延迟、错误率、时间筛选 |
| Settings | `/settings` | 用户设置、检索/分块/模型/Graph 分组、系统信息、安全状态、备份管理、保存与恢复默认 |

## API 模块

新增 `knowledge.js`、`chunks.js`、`evaluation.js`、`models.js`、`settings.js`、`backup.js`，并补齐 `documents.js` 的处理状态 / 详情 / 重试接口。所有页面调用真实后端 API，无数据时显示真实空状态，缺凭据的 Judge 指标显示 BLOCKED，不用 Mock 冒充。

## 验证结果

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 前端规范 | `npx eslint src` | PASS（0 error） |
| 前端单元测试 | `npx vitest run` | PASS（6 项） |
| 前端构建 | `npx vite build` | PASS |
| 页面渲染 | Playwright 逐页访问 | 11 页全部正常，0 控制台/接口错误 |

Playwright 验收逐页截图保存于 `reports/full_repair/screenshots/`（12 张含登录页）。页面渲染真实内容，导航正常，刷新正常，无白屏、无非预期 404/500。

## 说明

- 旧页面 `AdminKbView.vue`、`RetrievalTestView.vue` 按“不删除旧文件”要求保留，已不被路由引用。
- 修正了多页 lint 问题（v-else 指令、保留字 case、未使用导入等）。

## 结论

11 个产品页面与统一设计系统实现完成，全部页面连接真实后端并通过浏览器验收。**PASS**。
