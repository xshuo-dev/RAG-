# RAG Studio V2 — 前端页面审计报告

- 审计时间：2026-11-30
- 前端地址：`http://localhost:18080`（容器 `rag-studio-frontend`，healthy；nginx 生产构建 + 反代 `/api/`）
- 审计方式：无头 Chrome（playwright-core + 系统 Chrome）逐页访问 + 截图 + 控制台/网络监听
- 截图目录：`reports/full_audit/screenshots/`

## 一、实际路由与视图（仅 4 个）

`frontend/src/router/index.js` 定义 4 条路由，`App.vue` 仅 `<router-view />`：

| 路由 | 视图 | 角色守卫 | 状态 |
|---|---|---|---|
| `/login` | LoginView | 无 | PASS |
| `/chat` | ChatView | requiresAuth | PASS |
| `/admin` | AdminKbView | requiresAuth + requiresAdmin | PASS |
| `/tools` | RetrievalTestView | requiresAuth + requiresAdmin | PASS |

## 二、任务书 12 个目标页面完成度

| # | 目标页面 | 承载位置 | 状态 |
|---|---|---|---|
| 1 | Dashboard（首页） | `/admin` → 使用统计 tab | PARTIAL（无独立页面，功能可达） |
| 2 | 登录/注册 | `/login`（LoginView 含登录+注册） | PASS |
| 3 | Knowledge Bases | `/admin` → 知识库文档 tab | PARTIAL（无独立 KB 管理页，仅文档列表） |
| 4 | Documents | `/admin` → 知识库文档 tab | PARTIAL（可上传/列表/版本/删除，无独立页） |
| 5 | Chunk Explorer | 无路由无视图 | **MISSING** |
| 6 | Retrieval Lab | `/tools`（混合检索模式） | PARTIAL（可达，非独立 Lab 页） |
| 7 | Chat | `/chat` | PASS |
| 8 | Agent Trace | `/tools` Agent 模式 + `/admin` 请求追踪 tab | PARTIAL |
| 9 | Evaluation | 无路由无视图 | **MISSING** |
| 10 | Models | 无路由无视图 | **MISSING** |
| 11 | Observability | `/admin` 监控指标/请求追踪/审计日志 tab | PARTIAL（可达，无独立页） |
| 12 | Settings | 无路由无视图 | **MISSING** |

**结论：12 个目标页面中，仅 3 个完全 PASS，4 个 PARTIAL（复用 tab 承载），5 个完全缺失（Chunk Explorer / Evaluation / Models / Settings + 独立页面形态缺失）。**

## 三、无头浏览器实测

### 真实页面（零控制台/网络错误）

| 页面 | 路由 | 控制台错误 | pageError | API 4xx/5xx | 状态 |
|---|---|---|---|---|---|
| Login | `/login` | 0 | 0 | 0 | PASS |
| Chat | `/chat` | 0 | 0 | 0 | PASS |
| Admin | `/admin` | 0 | 0 | 0 | PASS |
| Tools | `/tools` | 0 | 0 | 0 | PASS |

4 个真实页面渲染正常，Element Plus 布局完整，无空白、无脚本错误、无 API 错误。

### 缺失页面（实测空白，无 404 兜底）

直接访问以下路由，**页面完全空白（body 无文本、无控制台错误、无 API 调用）**：

`/dashboard`、`/knowledge-bases`、`/documents`、`/chunk-explorer`、`/retrieval-lab`、`/evaluation`、`/models`、`/observability`、`/settings`

原因：路由表无这些路径，且 **SPA fallback 未配置**，未匹配路由不渲染任何内容。状态：**MISSING**。

### Admin 页 6 个 tab（实测可切换）

`使用统计`、`知识库文档`、`注册用户（12）`、`监控指标（51）`、`请求追踪（20）`、`审计日志（50）` —— 全部可点击切换，截图 `ui-admin-tab-0..5.png`。PASS。

## 四、前端缺陷

1. **Chat 错误信息显示 `[object Object]`**：SSE `error` 事件载荷为对象，ChatView 直接拼接为字符串，用户看到无意义文本。定位 `frontend/src/views/ChatView.vue:93`。状态：**FAIL（UI 展示缺陷）**。
2. **SPA 无 404/兜底**：未知路由静默空白，用户无提示。状态：**PARTIAL（体验缺陷）**。
3. **死代码客户端**：`fetchTraceDetail`、`analyzeDocument` 已定义但无任何视图调用。状态：**PARTIAL（冗余）**。

## 五、截图清单

`reports/full_audit/screenshots/`：`ui-login.png`、`ui-chat.png`、`ui-admin.png`、`ui-admin-tab-0..5.png`、`ui-tools.png`，以及 9 张空白路由 `ui-route_*.png`。

## 六、结论

- 已有 4 页面功能可用、渲染正常、无脚本错误：**PASS（已实现部分）**。
- 目标 12 页面覆盖不足，5 个完全缺失、多个仅以 tab 复用：**PARTIAL / MISSING（整体）**。
- Chat 错误展示缺陷需修复：**FAIL（单点）**。
