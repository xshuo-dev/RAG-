# P21 — 前端 11 页面完善（完成报告）

阶段分支：`feat/v2-completion-p21-frontend`
基线提交：`3918606`（P20）

## 目标
确保 11 个业务页面全部接入真实后端 API，具备加载/空/错误状态，
并重点补齐 Models（Provider/模型/探测/降级）与 Observability（Token/延迟/缓存/provider）。

## 页面与 API 映射（真实接入）

| # | 页面 | 路由 | API 模块 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | Dashboard | `/dashboard` | knowledge / observability / stats | PASS |
| 2 | Knowledge Bases | `/knowledge-bases` | knowledge | PASS |
| 3 | Documents | `/documents` | documents | PASS |
| 4 | Chunk Explorer | `/chunks` | chunks / knowledge | PASS |
| 5 | Retrieval Lab | `/retrieval` | retrieval / knowledge | PASS |
| 6 | Chat | `/chat` | chat / auth | PASS |
| 7 | Agent Trace | `/agent-trace` | observability | PASS |
| 8 | Evaluation | `/evaluation` | evaluation | PASS |
| 9 | Models | `/models` | models | PASS |
| 10 | Observability | `/observability` | observability / models | PASS |
| 11 | Settings | `/settings` | settings / backup | PASS |

扫描确认：11 页均无 `TODO/FIXME/mock/占位/假数据` 痕迹，均含 loading/error/empty 处理。

## 重点改动

### 1. Models 页（`ModelsView.vue` + 后端 `ProbeResponse`）
- Provider 表新增列：**延迟（latency_ms）、错误码（error_code）、最近验证（last_verified）**；
  状态列对 `degraded=true` 显示“降级”标签（悬浮显示 degradation_note）。
- 连接测试提示按真实结果区分：PASS 带延迟；BLOCKED 明确凭据无效；FAIL 带错误码。
- 后端 `ProbeResponse` 扩展 latency_ms / error_code / error_category / degraded /
  degradation_note / last_verified，`/api/models/providers/probe` 如实返回。

### 2. Observability 页（`ObservabilityView.vue`）
- 新增汇总卡：**LLM Token 总数、缓存命中率、成本（如实标注“未接入计价”，不编造）**。
- 新增 **Token 消耗（按模型）** 表：来自 `llm_tokens_total{model}` 真实计数器。
- 新增 **Provider 概览** 表：状态/延迟/错误/最近验证/降级，数据来自 `/api/models/providers`。
- 修复追踪详情弹窗缺陷：原 `v-model` 绑定字符串 id，关闭时被置为布尔值导致状态污染；
  改为独立布尔 `traceDialog`，`selectedTrace` 仅存 id。

### 3. Agent Trace 真实性（后端 `orchestrator.py`）
- `agent.llm.answer` span 成功后写入真实 `LLMCallStats` 属性：
  model / attempts / prompt_tokens / completion_tokens / total_tokens /
  degraded / finished。Agent Trace 详情可直接看到真实 Token，不伪造。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 前端 Lint | `npm run lint` | PASS |
| 前端单测 | `npm test`（vitest） | PASS（2 files / 6 tests） |
| 前端构建 | `npm run build` | PASS（仅 chunk 体积告警） |
| 后端全量测试 | `python -m pytest -q` | PASS（177 passed, 2 warnings） |
| 后端 Ruff | `ruff check app tests` | PASS |

## 能力状态

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 11 页真实 API 接入 | PASS | 代码与构建级验证 |
| Models 页 provider/探测/降级 | PASS | 真实字段展示 |
| Observability Token/缓存/provider | PASS | 真实计数器聚合 |
| Agent Trace 真实 Token | PASS | span 属性来自真实响应 |
| 成本指标 | PARTIAL | 未接入计价模型，如实显示“未接入计价” |
| 浏览器实机逐页验收 | NOT VERIFIED | 留待 P23 独立 E2E 覆盖 |
| 真实模型调用驱动的页面数据 | BLOCKED | DashScope 凭据无效（401） |

## 结论
P21 交付完成：11 页均接入真实 API，Models 与 Observability 补齐真实状态字段，
Agent Trace 展示真实 Token。构建/单测/后端回归全部通过；浏览器级 E2E 与真实模型
数据依赖 P23 与有效凭据，当前分别 NOT VERIFIED / BLOCKED。
