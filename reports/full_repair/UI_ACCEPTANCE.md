# 浏览器 UI 验收报告

- 状态：**PASS**
- 工具：Playwright（真实浏览器，Chromium）
- 访问地址：前端 `http://localhost:18080`（nginx + SPA + /api 反代至后端）
- 截图目录：`reports/full_repair/screenshots/`
- 分支：`feat/v2-full-product-repair`

## 验收方法

使用真实运行的前端，以管理员登录后逐页访问 11 个业务页面，采集：

- 页面是否正常打开、导航是否正确、刷新是否正常。
- 控制台未处理错误、Network 非预期 4xx/5xx。
- 无白屏、无明显布局错乱。
- 页面是否渲染真实内容（非空壳）。

## 截图清单（12 张）

`00-login.png`、`dashboard.png`、`knowledge-bases.png`、`documents.png`、`chunks.png`、`retrieval.png`、`chat.png`、`agent-trace.png`、`evaluation.png`、`models.png`、`observability.png`、`settings.png`

## 逐页结果

| 页面 | 路由 | 打开 | 控制台/接口错误 | 渲染内容 |
| --- | --- | --- | --- | --- |
| Dashboard | /dashboard | 正常 | 无 | 真实统计卡片（知识库/文档/用户/会话/指标） |
| Knowledge Bases | /knowledge-bases | 正常 | 无 | 真实知识库列表与操作 |
| Documents | /documents | 正常 | 无 | 真实文档列表与状态 |
| Chunk Explorer | /chunks | 正常 | 无 | Chunk 列表与筛选 |
| Retrieval Lab | /retrieval | 正常 | 无 | 检索配置与执行区 |
| Chat | /chat | 正常 | 无 | 会话与提问区 |
| Agent Trace | /agent-trace | 正常 | 无 | Trace 列表/详情 |
| Evaluation | /evaluation | 正常 | 无 | 数据集/任务/指标 |
| Models | /models | 正常 | 无 | Provider 状态与模型目录 |
| Observability | /observability | 正常 | 无 | Metrics/Traces/Audit 真实数据 |
| Settings | /settings | 正常 | 无 | 分组设置、系统信息、安全状态、备份管理 |

## 错误统计

- 控制台错误：**0**
- 页面异常（pageerror）：**0**
- API 非预期 4xx/5xx：**0**
- 采集到的完整错误列表见 `screenshots/_errors.json`（空数组）。

## 功能可用性说明

- 检索、知识库、文档、分块、评估、模型、备份等数据类功能可真实操作。
- 依赖真实模型的生成类功能（Chat 回答、Judge 指标、OCR 深度验证）因 DashScope 401 处于 BLOCKED，前端明确显示真实状态，未伪造模型回答。

## 结论

11 个业务页面均正常打开、导航正确、刷新正常、无控制台/接口错误、无白屏，均渲染真实内容。**PASS**。
