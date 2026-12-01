# RAG Studio V2 — 前后端全量体检与 UI 完整性审计 · 最终总结

- 审计时间：2026-11-30
- 审计分支：`feat/v2-p0-p10` @ `3cb4d6b`（main @ `721bd03`）
- 审计性质：**只读审计/测试/定位/报告**——未修改代码、未提交、未推送、未动数据/卷
- 配套报告：`PROJECT_STRUCTURE_AUDIT`、`BACKEND_API_AUDIT`、`FRONTEND_PAGE_AUDIT`、`API_CONTRACT_MATRIX`、`INTEGRATION_TEST_REPORT`、`UI_UX_AUDIT`、`TEST_EXECUTION_REPORT`、`ISSUE_REGISTER`、`REPAIR_ROADMAP`
- 截图：`reports/full_audit/screenshots/`

## 一、核心结论

项目**工程基线扎实、核心业务链路真实可用**，但**V2 能力覆盖不完整、真实模型被外部凭据阻断**。

- **可用且真实**：认证、文档管理闭环、混合检索主体、可观测性、前端 4 页面渲染，均经真实调用/无头浏览器验证。
- **被外部阻断**：LLM 生成与 Rerank 因 DashScope **HTTP 401** 不可用（BLOCKED，非代码缺陷）。
- **能力缺失**：知识库、评估、模型/设置、分块、备份 等后端接口**完全缺失（MISSING）**，对应前端页面亦缺失。

## 二、关键数据

| 指标 | 值 |
|---|---|
| 后端 HTTP 操作总数 | **28** |
| 前端 API 客户端函数数 | 25（视图实际调用 23） |
| 前后端契约匹配 | **23 匹配** |
| 契约缺陷 | 1（`/api/chat` SSE error 载荷） |
| 前端调用但后端缺失 | 0 |
| 后端已实现但前端未用（悬空） | 2（analyze、traceDetail） |
| 完全缺失的接口组 | 6（KB/Eval/Models/Settings/Chunk/Backup） |
| 目标页面（12） | 3 PASS / 4 PARTIAL / 5 MISSING |
| 后端 pytest | 107 passed |
| 后端 ruff（app/tests） | 通过；loadtest 11 errors |
| 前端 eslint / vitest / build | 全部通过 |

## 三、状态汇总

| 维度 | 结论 |
|---|---|
| 项目结构与数据层 | PASS |
| 后端核心 API | PASS |
| 后端能力覆盖率 | PARTIAL / MISSING |
| 前端已实现页面 | PASS |
| 前端目标页面覆盖 | PARTIAL / MISSING |
| 前后端契约 | PASS（1 处缺陷 FAIL） |
| 测试体系 | PASS（loadtest lint FAIL） |
| 真实模型调用 | **BLOCKED（401）** |

## 四、主要问题（Top）

1. **P0**：DashScope LLM/Rerank 401，生成与重排不可用（ISS-01/02，BLOCKED）。
2. **P1**：Chat 错误显示 `[object Object]`（ISS-03，FAIL）。
3. **P1**：知识库、评估、分块接口缺失（ISS-04/05/06，MISSING）。
4. **P2**：模型/设置/备份接口与对应页面缺失（ISS-07/08/09，MISSING）。
5. **P2**：SPA 无 404 兜底、前端死代码、loadtest lint 违规（ISS-10/11/12）。

## 五、修复建议顺序

1. R2 前端契约修复 + R7 规范收尾（低风险，立即）。
2. R1 真实凭据打通（外部，催办）。
3. R3→R4→R5 后端接口补齐，R6 前端页面同步。
4. R7 质量项 + R8 OCR。

详见 `REPAIR_ROADMAP.md`。

## 六、停止条件与后续

- 本阶段为**纯审计**，未做任何代码/数据改动，未提交推送。
- 服务保持运行：前端 `http://localhost:18080`、后端 `http://localhost:8000`。
- **等待项目负责人审核**本套报告与 `REPAIR_ROADMAP.md`，再授权进入修复开发。
- 真实模型凭据未解决前，**不得将项目标记为生产就绪**。

## 七、附：阶段十一问题答复

1. **后端 API 总数**：28 个操作（27 业务 + health）。
2. **前端实际调用数**：19 个（客户端定义 22，3 个未被视图调用）。
3. **契约匹配数**：18 个完全匹配；1 个契约缺陷（`/api/chat` error）。
4. **缺失路由数**：6 组（KB/Eval/Models/Settings/Chunk/Backup），实测均 404。
5. **无前端入口的后端 API**：`/api/documents/analyze`、`/api/traces/{id}`（悬空）；`/metrics`(Prometheus)、`/api/health`（运维用途，合理）。
6. **11 个目标页面完成度**：3 PASS、4 PARTIAL、5 MISSING。
7. **完全未实现页面**：Chunk Explorer、Evaluation、Models、Settings（+ 独立形态的 Dashboard/KB/Documents 等）。
8. **只有 UI 无后端**：无（前端调用的接口后端都存在）。
9. **只有后端无 UI**：`analyze`、`traceDetail`（功能存在但未接入视图）。
10. **真实模型阻断**：是，DashScope LLM 与 Rerank 均 401，记 BLOCKED。
11. **整体完成度**：核心链路可用（PASS），V2 能力覆盖约 **60%**（口径：12 目标页面中 7 个有承载，接口层多数 V2 能力缺失）。
12. **修复顺序**：见第五节 / `REPAIR_ROADMAP.md`（R2→R7→R1→R3→R4→R5→R6→R8）。

