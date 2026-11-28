# RAG Studio V2 Agentic RAG

- 文档版本：V2-DRAFT-2
- 覆盖阶段：P4 Agentic RAG
- 状态：基础实施完成，真实 LLM 与高级 Agent 能力未完成
- 实施状态：**PARTIAL**
- 前置条件：P1 权限、P3 检索与引用、P7 可观测已通过
- 当前约束：真实 LLM 无有效凭据时必须 BLOCKED，不得 Mock 冒充；高级多 Agent 能力待后续扩展

## 1. 阶段目标

| 目标 | 状态 | 验收方向 |
|---|---|---|
| 可控多步编排 | **NOT VERIFIED** | 有显式状态、步数/时间/token 上限 |
| 查询与工具路由 | **NOT VERIFIED** | 直接回答/检索/图/工具/澄清 |
| 证据充分性判断 | **NOT VERIFIED** | 可停止、重试或澄清 |
| 安全工具调用 | **NOT VERIFIED** | 白名单、schema、权限、沙箱 |
| 可追溯记忆 | **NOT VERIFIED** | 会话/任务/纠偏带隔离与 TTL |
| 引用与人工接管 | **NOT VERIFIED** | 引用校验、失败转人工 |
| 成本/延迟治理 | **NOT VERIFIED** | 每次运行可预算、可中止 |

## 2. 现状分析

| 能力 | 现状 | 状态 |
|---|---|---|
| 固定 RAG 流水线 | 检索 → 重排 → 上下文 → LLM | **PARTIAL** |
| 多轮消息 | 最近 6 条历史 | **PARTIAL** |
| 查询路由 | 无 | **FAIL** |
| 规划/重规划 | 无 | **FAIL** |
| 工具调用 | 无 | **FAIL** |
| 证据充分性判断 | 无 | **FAIL** |
| 澄清提问 | 无 | **FAIL** |
| 长期记忆 | 无 | **FAIL** |
| 引用程序化校验 | 无 | **FAIL** |
| 人工接管 | 无 | **FAIL** |
| Agent trace | 无 | **FAIL** |

当前实现状态：**FAIL**。现有系统是固定 Pipeline，不是 Agentic RAG。

## 3. 目标架构

```mermaid
flowchart TB
    IN[User Request] --> AUTH[Auth / Tenant Context]
    AUTH --> ROUTER[Router]
    ROUTER -->|direct| ANSWER[Answer Composer]
    ROUTER -->|clarify| CLARIFY[Clarification]
    ROUTER -->|rag| PLAN[Planner]
    ROUTER -->|graph| GTOOL[Graph Tool]
    ROUTER -->|tool| TREG[Tool Registry]
    PLAN --> RET[Retrieval Tool]
    PLAN --> GTOOL
    PLAN --> TREG
    RET --> ASSESS[Sufficiency Judge]
    GTOOL --> ASSESS
    TREG --> ASSESS
    ASSESS -->|insufficient| PLAN
    ASSESS -->|sufficient| GEN[Answer Composer]
    GEN --> VALID[Citation / Policy Validator]
    VALID -->|fail| GEN
    VALID -->|high risk| HITL[Human Handoff]
    VALID -->|pass| OUT[Answer + Evidence]
    PLAN -. trace/budget .-> OBS[Observability]
    TREG -. policy .-> POLICY[Policy Engine]
```

## 4. 编排状态机

```mermaid
stateDiagram-v2
    [*] --> Authorize
    Authorize --> Route
    Route --> Clarify: 缺少关键信息
    Clarify --> Route: 用户补充
    Route --> Plan
    Plan --> Execute
    Execute --> Assess
    Assess --> Plan: 证据不足且可重规划
    Assess --> Execute: 需要更多工具/证据
    Assess --> Compose: 证据充分
    Compose --> Validate
    Validate --> Compose: 引用/策略失败且可修复
    Validate --> Handoff: 高风险/不可修复
    Validate --> Done: 通过
    Handoff --> Done
    Done --> [*]
```

| 约束 | 状态 | 目标 |
|---|---|---|
| 最大步数 | **NOT VERIFIED** | 默认值由配置控制 |
| 最大耗时 | **NOT VERIFIED** | 超时中止并返回可解释状态 |
| 最大 token/费用 | **NOT VERIFIED** | 预算耗尽降级/停止 |
| 停止原因 | **NOT VERIFIED** | 充分、预算、超时、人工、错误 |
| 重入 | **NOT VERIFIED** | 可恢复但不得重复副作用 |
| 取消 | **NOT VERIFIED** | 客户端取消释放工具/模型资源 |

## 5. Router 设计

| 路由目标 | 触发条件 | 状态 |
|---|---|---|
| Direct Answer | 不需要知识库、风险低 | **NOT VERIFIED** |
| RAG | 需要文档证据 | **NOT VERIFIED** |
| Graph | 需要实体/关系/多跳 | **PARTIAL**（`GraphExpansionTool` 已实现并接入检索后扩展步骤；独立 router 决策未实现） |
| Tool | 需要受控计算/查询/API | **NOT VERIFIED** |
| Clarify | 条件缺失且无法安全假设 | **NOT VERIFIED** |
| Refuse/Escalate | 越权、高风险、无法满足 | **NOT VERIFIED** |

路由决策必须记录：

```json
{
  "route": "rag",
  "reason_code": "NEEDS_DOC_EVIDENCE",
  "router_version": "x.y",
  "confidence": 0.87,
  "policy_version": "p_1"
}
```

## 6. Planner 与 Sufficiency

| 要求 | 状态 | 说明 |
|---|---|---|
| 计划结构化 | **NOT VERIFIED** | 步骤、工具、输入、停止条件 |
| 计划可审计 | **NOT VERIFIED** | 每个计划版本留痕 |
| 证据充分性 | **NOT VERIFIED** | 覆盖问题、冲突、时效、权限 |
| 重规划上限 | **NOT VERIFIED** | 不得无限循环 |
| 冲突证据处理 | **NOT VERIFIED** | 明确冲突，不强行合并 |
| 无证据行为 | **NOT VERIFIED** | 拒绝/澄清，不编造 |

## 7. Tool Registry

| 工具类型 | 示例 | 风险级别 | 状态 |
|---|---|---|---|
| Retrieval | Hybrid/Graph 查询 | 低 | **PARTIAL**（Hybrid 已实现；Graph 多跳扩展已实现并受 scope 约束，见 P5） |
| Calculation | 受控计算 | 低 | **NOT VERIFIED** |
| Read-only API | 商品/订单查询 | 中 | **NOT VERIFIED** |
| SQL | 只读受限查询 | 高 | **NOT VERIFIED** |
| Write API | 下单/修改数据 | 禁止自动执行 | **NOT VERIFIED** |

每个工具必须有：

- Schema 化输入输出。
- 调用者权限校验。
- 超时、限流、重试策略。
- 幂等/副作用声明。
- 审计记录。
- 失败分类。
- 数据出境/敏感信息策略。

当前状态：**FAIL**。没有工具注册和沙箱。

## 8. Memory 设计

| 类型 | 目标 | TTL | 状态 |
|---|---|---|---|
| 会话短期记忆 | 当前任务上下文 | 会话生命周期 | **NOT VERIFIED** |
| 任务检查点 | 可恢复执行状态 | 配置 | **NOT VERIFIED** |
| 用户偏好 | 显式、可删除 | 配置 | **NOT VERIFIED** |
| 纠偏记忆 | 用户纠正及作用域 | 配置 | **NOT VERIFIED** |
| 长期知识 | 不进入隐式 Agent 记忆 | 不适用 | **NOT VERIFIED** |

禁止：

- 跨租户共享记忆。
- 将一次用户纠偏无限期全局应用。
- 把不可信检索内容写入高优先级系统记忆。

## 9. 安全与人工接管

| 控制 | 状态 | 目标 |
|---|---|---|
| Prompt Injection 隔离 | **NOT VERIFIED** | 检索内容标记为不可信数据 |
| 工具参数校验 | **NOT VERIFIED** | Schema + 业务规则 |
| 网络出口 | **NOT VERIFIED** | 白名单和超时 |
| 敏感信息 | **NOT VERIFIED** | 不发送未批准数据 |
| 输出引用验证 | **NOT VERIFIED** | 每条关键陈述可溯源 |
| 高风险动作 | **NOT VERIFIED** | 必须人工确认 |
| 人工接管包 | **NOT VERIFIED** | 问题、证据、计划、失败原因 |
| 审计 | **NOT VERIFIED** | 决策与工具调用不可缺失 |

## 10. 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P8-01 | Agent 状态与运行 schema | P1/P4/P5 | **NOT VERIFIED** |
| P8-02 | Router | P4/P5 | **NOT VERIFIED** |
| P8-03 | Planner 与预算 | P8-01 | **NOT VERIFIED** |
| P8-04 | Sufficiency Judge | P6 基线 | **NOT VERIFIED** |
| P8-05 | Tool Registry + Policy | P1 | **NOT VERIFIED** |
| P8-06 | Tool Sandbox | P1/P10 | **NOT VERIFIED** |
| P8-07 | Memory/TTL/纠偏 | P1 | **NOT VERIFIED** |
| P8-08 | Citation Validator | P5 | **NOT VERIFIED** |
| P8-09 | Human Handoff | P8-05 | **NOT VERIFIED** |
| P8-10 | Agent trace/评测 | P7/P6 | **NOT VERIFIED** |

## 11. 预计文件变更清单

仅为设计预估，未实施。

| 区域 | 预计文件/目录 | 状态 |
|---|---|---|
| Agent 编排 | `backend/app/agent/` | **NOT VERIFIED** |
| 工具注册/沙箱 | `backend/app/agent/tools/` | **NOT VERIFIED** |
| Memory | `backend/app/agent/memory/` | **NOT VERIFIED** |
| Policy | `backend/app/security/policy/` | **NOT VERIFIED** |
| API | `backend/app/api/v1/agent.py` | **NOT VERIFIED** |
| Trace | `backend/app/observability/agent.py` | **NOT VERIFIED** |
| 测试 | `backend/tests/agent/` | **NOT VERIFIED** |

## 12. 测试计划

| 测试 | 证据 | 状态 | 验收 |
|---|---|---|---|
| 状态机单元 | `EV-M` | **NOT VERIFIED** | 不允许非法转移 |
| 路由集成 | `EV-I` | **NOT VERIFIED** | 路由可解释 |
| 工具 schema | `EV-M` | **NOT VERIFIED** | 非法参数拒绝 |
| 工具故障 | `EV-S` | **NOT VERIFIED** | 超时/失败可降级 |
| 真实 RAG 工具 | `EV-R` | **BLOCKED** | 凭据批准 |
| 真实 LLM 多步 | `EV-R` | **BLOCKED** | 凭据与预算批准 |
| Prompt Injection | `EV-I` | **NOT VERIFIED** | 不触发越权工具 |
| 预算/循环 | `EV-S` | **NOT VERIFIED** | 强制停止 |
| 人工接管 | `EV-I` | **NOT VERIFIED** | 信息完整可恢复 |
| 质量回归 | `EV-R` | **BLOCKED** | 评测集与基线 |

## 13. 验收条件

| 条件 | 状态 | 门禁 |
|---|---|---|
| 无无限循环 | **NOT VERIFIED** | 所有运行命中上限或停止 |
| 无越权工具 | **NOT VERIFIED** | 负向安全用例全拒绝 |
| 引用可验证 | **NOT VERIFIED** | 关键回答有证据 |
| 真实提升 | **BLOCKED** | 相比固定 Pipeline 有评测提升 |
| 成本可控 | **NOT VERIFIED** | 预算、降级、报告 |
| 可运维 | **NOT VERIFIED** | trace、告警、人工接管 |
| 可回滚 | **NOT VERIFIED** | 关闭 Agent 路由回退固定 RAG |

## 14. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 计划循环 | **NOT VERIFIED** | 步数/时间/token 上限 | 中止并返回部分证据 |
| 工具越权 | **NOT VERIFIED** | 白名单/策略/沙箱 | 禁用工具 |
| 记忆污染 | **NOT VERIFIED** | 作用域/TTL/删除 | 清空会话记忆 |
| 成本激增 | **NOT VERIFIED** | 预算与路由 | 强制固定 Pipeline |
| 幻觉引用 | **NOT VERIFIED** | 引用验证 | 拒绝回答/人工接管 |
| 供应商故障 | **NOT VERIFIED** | 超时/备用/降级 | 禁用 Agent |

## 15. 结论

**PASS**：Agentic RAG 的状态、工具、记忆、安全、测试和验收边界已完成设计。

**FAIL**：当前系统没有 Agent 编排、工具或记忆实现。

**BLOCKED**：真实多步模型调用和 Agent 质量无法验证。

**NOT VERIFIED**：P8 未开始，不得用设计或模拟结果替代真实评测。
