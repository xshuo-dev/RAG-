# P20 — Agentic RAG 增强与验证（完成报告）

阶段分支：`feat/v2-completion-p20-agent`
基线提交：`6aa1499`（P19）

## 目标
在现有有界 Agent 循环（planner/tools/evidence/answer/citations）基础上补齐：
证据驱动的多轮补检、真实 Token 统计进入 Agent Trace、明确的拒答与停止语义，
并保持无真实凭据时如实 BLOCKED，不伪造 span/token/延迟。

## 改造前现状
- `agent/` 已有：HeuristicPlanner、KnowledgeSearchTool、DocumentOutlineTool、
  GraphExpansionTool、证据充分性评估、引用校验、max_steps / max_tool_calls /
  timeout 护栏、证据不足拒答（`知识库中暂无相关信息。`）。
- 缺陷 1：`llm_answer` 未接收 `LLMCallStats`，Agent Trace 无真实 Token/延迟。
- 缺陷 2：静态计划耗尽后直接 `plan_exhausted`，无基于证据缺口的补充检索，
  “证据驱动下一步”不完整。

## 交付内容

### 1. 真实 Token 统计接入 Trace（`agent/answer.py` + `agent/orchestrator.py`）
- `llm_answer(..., *, stats: LLMCallStats | None)`，把统计对象透传给
  `complete_chat(..., stats=stats)`，数据全部来自真实响应解析。
- Orchestrator 在 LLM 分支创建 `LLMCallStats(provider, model)` 并写入
  `trace["llm"]`：provider/model/attempts/latency_ms/prompt/completion/total
  tokens/degraded/last_error_code/finished/attempted。
- 抽取式（extractive）模式 `trace["llm"]["attempted"]=False`、token 为 0，
  不虚报调用。

### 2. 证据驱动多轮补检（`agent/orchestrator.py`）
- 新增 `_refine_actions`：静态计划耗尽且证据不足时，针对
  `evidence.uncovered_subqueries` 生成**尚未尝试**的补充查询
  （优先原句，其次原句+同义词扩展），动作 reason=`evidence_gap_refine`。
- 受 `agent_max_refinements`（默认 1）、`agent_max_tool_calls`、`agent_max_steps`、
  timeout 四重护栏约束，不会无限循环。
- 补充动作写入 `trace["refinements"]` 与 `steps`，Trace 真实反映动态计划。

### 3. 配置（`core/config.py`）
- 新增 `agent_max_refinements: int = 1`。

### 4. 测试（`tests/test_agent.py` 新增 3 项）
- `test_agent_records_llm_token_stats_in_trace`：LLM 分支 token/latency 写入 trace。
- `test_extractive_agent_does_not_mark_llm_attempted`：抽取式不标记 LLM 调用。
- `test_agent_refines_retrieval_on_evidence_gap`：证据缺口触发 `evidence_gap_refine`。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| Agent 测试 | `pytest tests/test_agent.py -q` | PASS（14 passed） |
| Ruff | `ruff check app tests` | PASS（All checks passed） |
| 后端全量测试 | `python -m pytest -q` | PASS（177 passed, 2 warnings） |

## 能力状态

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| 规划 / 工具调用 / 停止规则 | PASS | 真实执行，含四重护栏 |
| 证据充分性评估 | PASS | 确定性覆盖度计算 |
| 证据驱动多轮补检 | PASS | 新增 `evidence_gap_refine` |
| 引用校验 | PASS | `validate_citations` 集成，未通过降级 PARTIAL |
| 证据不足拒答 | PASS | 返回固定拒答，不调用 LLM |
| Token 统计进入 Trace | PASS | 结构已接入并由单测验证 |
| 真实 LLM 回答 | BLOCKED | DASHSCOPE_API_KEY 无效（HTTP 401），未做真实调用 |

## 真实性与边界
- 单测中的 `fake_llm` 仅验证 **统计接线**，不冒充真实模型调用。
- 真实 DashScope LLM 仍 **BLOCKED**（凭据 401），不计入 PASS。
- 未修改检索证据与停止条件，未绕过引用校验。

## 结论
P20 交付完成：Agent 循环具备证据驱动的多轮补检、真实 Token 统计与严格停止语义。
真实 LLM 端到端回答依赖有效凭据，当前 **BLOCKED**。
