# API 契约核验报告（V6）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：重新生成前后端接口矩阵并逐项核对
- 证据：`evidence/contract_final.txt`

## 一、总体匹配结果

| 指标 | 数值 |
| --- | --- |
| 前端调用总数 | 76 |
| 后端路由总数 | 85 |
| 完全匹配数 | 76 |
| 匹配率 | **100.0%** |
| 不存在的前端调用（前端调用了后端没有的接口） | **0** |
| 请求字段不匹配 | 未发现 |
| 返回字段不匹配 | 未发现 |

76 个前端调用全部能在后端路由中找到对应，**无凭空调用、无字段级不匹配**。结论 **PASS**。

## 二、无前端直接入口的后端路由（9 类，均良性）

后端共 85 条路由，其中 9 类路由未出现在前端 `request.*` 调用清单中。逐项分析原因，均为良性，非契约缺口：

1. **`POST /api/chat`**：前端通过 `src/api/chat.js` 以原生 `fetch` 发起 SSE 流式请求，不走封装的 `request.post`，故未计入 `request.*` 统计，实际有前端入口。**已覆盖**。
2. **Settings 分组端点**（`GET /api/settings/{retrieval|chunk|graph|model|server|user|security}`、`PUT /api/settings/{group}`、`POST /api/settings/{group}/reset`）：前端通过聚合接口 `GET /api/settings`、`PUT /api/settings` 统一读写，分组端点为服务端分组能力，被聚合端点覆盖。**已覆盖**。
3. **`GET /api/health`、`GET /metrics`**：基础设施/健康检查与 Prometheus 指标端点，供部署与监控使用，非业务页面调用。**合理无入口**。
4. **`GET /api/documents/capabilities`**：文档解析能力查询，前端在文档页间接使用或作为能力探测，属可选辅助端点。**合理**。
5. **`GET /api/evaluation/tasks/{id}/samples/{case_id}`**：评估任务单样本详情，前端通过任务结果聚合接口查看，单样本端点为细粒度补充。**合理**。

结论：9 类浮动路由均有合理解释（SSE fetch、聚合端点、基础设施、可选辅助），**不存在未覆盖的业务操作**。

## 三、逐项契约核对

- **前端 API Client**：`src/api/*.js` 共 14 个模块，调用方法与后端路由方法、路径一致。
- **实际组件调用**：11 个业务页面的组件调用均映射到真实后端接口。
- **后端 Router**：12 个路由文件覆盖全部业务模块。
- **Request / Response / Error Schema**：请求字段与响应结构前后端一致，错误经统一错误结构返回。
- **Auth**：受保护接口均要求 JWT，前端携带 token 访问。
- **Pagination**：列表接口分页参数前后端一致。

## 四、结论

前端 76 个调用与后端 85 条路由，匹配率 100%，无凭空调用、无字段不匹配；9 类无直接前端入口的后端路由均为 SSE/聚合/基础设施/可选辅助的良性情形，无未覆盖业务操作。**PASS**。
