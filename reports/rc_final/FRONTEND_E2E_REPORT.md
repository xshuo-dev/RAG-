# 前端与 API 全量验收报告（RCF-08）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 访问地址：`http://localhost:18080/`
- 结论：**PASS（本地候选环境）**

## 1. 页面验收

使用 Playwright + Chromium 真实浏览器访问，证据：
`reports/rc_final/evidence/playwright_rc_final.json`，截图：
`reports/rc_final/screenshots/`（20 张）。

| 页面 | 路由 | HTTP | 关键内容 | API 错误 | Console 错误 |
| --- | --- | --- | --- | --- | --- |
| Dashboard | `/dashboard` | 200 | 知识库数量 | 0 | 0 |
| Knowledge Bases | `/knowledge-bases` | 200 | 知识库列表 | 0 | 0 |
| Documents | `/documents` | 200 | 文档列表 | 0 | 0 |
| Chunk Explorer | `/chunks` | 200 | 分块列表 | 0 | 0 |
| Retrieval Lab | `/retrieval` | 200 | 检索配置 | 0 | 0 |
| Chat | `/chat` | 200 | 对话界面 | 0 | 0 |
| Agent Trace | `/agent-trace` | 200 | 追踪详情 | 0 | 0 |
| Evaluation | `/evaluation` | 200 | 数据集/任务 | 0 | 0 |
| Models | `/models` | 200 | Provider 状态 | 0 | 0 |
| Observability | `/observability` | 200 | 指标与持久化 | 0 | 0 |
| Settings | `/settings` | 200 | 设置项 | 0 | 0 |
| Admin Center | `/admin` | 200 | 管理员专属页面 | 0 | 0 |

全局结果：

- `page_errors = 0`
- `failed_requests = 0`
- `console_errors = 1`，为普通用户权限测试**故意触发**的 `/api/auth/users` 403，不是业务故障。

## 2. 权限与登录

| 场景 | 结果 | 状态 |
| --- | --- | --- |
| 管理员登录 | HTTP 200，跳转 `/admin` | PASS |
| 管理员刷新 Admin 页面 | 正常加载 | PASS |
| 普通用户登录 | HTTP 200，跳转 `/chat` | PASS |
| 普通用户访问 `/admin` | 重定向到 `/chat` | PASS |
| 普通用户调用管理员 API | HTTP 403 | PASS（预期） |
| 匿名访问 `/admin` | 重定向 `/login` | PASS |
| 退出登录后访问 `/admin` | 重定向 `/login` | PASS |

## 3. Observability 页面

| 检查项 | 结果 |
| --- | --- |
| “指标持久化”面板 | 存在 |
| 持久化序列 | 显示 |
| 采样数 | 显示 |
| Provider Probe 次数 | 显示 |
| Prompt Tokens | 显示 |
| 成本 UNKNOWN | 显示 |
| `/api/metrics/persistence` | HTTP 200，series=95，samples=2775（验收时点） |

## 4. Models 页面

- DeepSeek LLM：`CONFIGURED`，最近 Probe `QUOTA_EXHAUSTED` / HTTP 402 / quota。
- Embedding：`local_hash`，`DEGRADED`。
- Rerank / OCR：`BLOCKED`（`DASHSCOPE_API_KEY` 未配置）。
- Judge：`NOT VERIFIED`。
- Rerank 熔断状态与手动重置按钮可见。
- Probe 历史与错误分类可见。
- 页面不展示任何密钥明文。

## 5. 响应式

在 760px 宽度下检查 Dashboard、Chat、Observability：

- 三页均无横向溢出（`scrollWidth == innerWidth`）。

## 6. 前端质量门禁

| 检查 | 结果 |
| --- | --- |
| ESLint | PASS |
| Vitest | 2 个文件 / 6 项测试通过 |
| Vite production build | PASS（仅 chunk >500kB 提示） |
| npm audit（官方 registry） | 0 漏洞 |

## 7. 限制

- 真实 LLM 生成受额度限制，Chat 页面无法展示真实模型回答。
- 真实 Rerank / OCR / Judge 受 Key 限制，页面状态为 BLOCKED/NOT VERIFIED。
- 以上限制已在页面与报告中明确标记，未使用 Mock 伪装。
- 已知小问题：Observability“最近落盘”时间直接展示后端 UTC ISO 字符串，未标注时区，与其他页面的本地时间展示不一致；
  不影响指标正确性，列为后续 UI 优化项。

## 8. 状态

| 项目 | 状态 |
| --- | --- |
| 12 个业务页面加载 | PASS |
| 页面关键内容渲染 | PASS |
| 页面级 API 调用 | PASS |
| 权限与重定向 | PASS |
| 响应式布局 | PASS |
| Console/Page/Request 错误 | PASS（1 个预期 403） |
| 真实模型交互 | BLOCKED |
