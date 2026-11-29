# P4 Agentic RAG 验收报告

- 日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 提交前基线：`d0d18e4`
- 结论：**PASS / PARTIAL**
- 验收范围：受约束的单 Agent 编排、规划、检索工具、证据充分性、停止条件、引用校验、权限隔离、API 与观测。

## 1. 实施范围

| 能力 | 实现位置 | 状态 | 说明 |
|---|---|---|---|
| 启发式规划 | `backend/app/agent/planner.py` | **PASS** | 主问题、子问题、目录 outline、同义词扩展检索。 |
| 检索工具 | `backend/app/agent/tools.py` | **PASS** | 仅调用 scoped Hybrid Retrieval，工具无法绕过授权 scope。 |
| 目录工具 | `backend/app/agent/tools.py` | **PASS** | 只读取 scope 内 active version chunks。 |
| 证据评估 | `backend/app/agent/evidence.py` | **PASS** | 子问题覆盖率、最小重叠、最少来源、未覆盖子问题。 |
| 编排与停止条件 | `backend/app/agent/orchestrator.py` | **PASS** | 步数、工具数、超时、证据充分、计划耗尽、LLM 阻塞等显式原因。 |
| 抽取式回答 | `backend/app/agent/answer.py` | **PASS** | 逐句抽取并附加 `[n]`，明确不是 LLM。 |
| 真实 LLM 回答 | `backend/app/agent/answer.py` | **PARTIAL / BLOCKED** | 代码路径完整，无有效凭据时显式 BLOCKED。 |
| Agent API | `backend/app/api/agent.py` | **PASS** | `POST /api/agent/answer`，返回 plan/steps/evidence/trace。 |
| 权限校验 | `backend/app/api/agent.py` | **PASS** | 复用 `resolve_retrieval_scope`，越权 KB/文档返回 403/404/409。 |
| 观测 | `backend/app/api/agent.py`、`backend/app/agent/orchestrator.py` | **PASS** | Agent duration、tool calls、请求指标与 trace span。 |

## 2. 测试与真实运行证据

| 验证项 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 静态检查 | `..\.venv\Scripts\python.exe -m ruff check app tests` | **PASS** | 无错误。 |
| 后端测试 | `..\.venv\Scripts\python.exe -m pytest -q` | **PASS** | `93 passed`。 |
| Agent 测试 | `..\.venv\Scripts\python.exe -m pytest tests\test_agent.py -q` | **PASS** | `11 passed`，覆盖规划、边界停止、无证据、抽取引用、LLM 阻塞、越权 API。 |
| 后端启动 | `..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | **PASS** | `/api/health` 返回 `ok`，Milvus Lite 启动成功。 |
| Agent 抽取式问答 | `POST /api/agent/answer` | **PASS** | `status=PASS`、`stop_reason=evidence_sufficient`、`answer_mode=extractive`、5 个来源、`citations.valid=true`、1 次工具调用。 |
| Agent trace | `GET /api/traces/{trace_id}` | **PASS** | 真实请求含 `http.request`、`agent.scope.resolve`、`agent.run`、`agent.tool.retrieve` 4 个 span。 |
| Agent 指标 | `GET /api/metrics` | **PASS** | 包含 `agent_requests_total`、`agent_tool_calls_total`。 |
| 权限隔离 | `POST /api/agent/answer`，请求 `kb_ids=[999]` | **PASS** | HTTP 403，拒绝越权知识库。 |
| LLM 无凭据阻塞 | 以 `AGENT_ANSWER_PROVIDER=llm` 启动并请求 | **BLOCKED** | `status=BLOCKED`、`stop_reason=llm_blocked`、`answer_mode=llm`、警告 `DASHSCOPE_API_KEY 未配置`。 |

证据文件：

- `reports/p4-live-agent-result.json`
- `reports/p4-live-trace-detail.json`
- `reports/p4-live-trace-scope-result.json`
- `reports/p4-live-observability-result.json`
- `reports/p4-live-llm-blocked-result.json`

## 3. 证据级别

- `EV-M`：Agent 规划、停止条件、引用、越权、LLM 阻塞等单元与契约测试。
- `EV-I`：后端真实启动、Agent API、本地 Milvus Lite、指标和 trace 的本地集成验证。
- `EV-S`：抽取式回答基于本地 `local_hash` Embedding 与 lexical Rerank 降级，不代表真实语义模型质量。
- `EV-R`：LLM 真实调用路径已实现，但当前无有效凭据，实际调用为 **BLOCKED**，未伪造成功结果。

## 4. 未完成与缺口

| 能力 | 状态 | 说明 |
|---|---|---|
| 真实 LLM 答案 | **BLOCKED** | 缺少有效模型凭据，禁止 Mock 冒充。 |
| LLM 规划器 | **NOT VERIFIED** | 当前仅实现确定性启发式规划，LLM planner 未启用。 |
| Agent 会话记忆与持久化 | **NOT VERIFIED** | Agent API 每次请求独立执行，未接入多轮会话存储。 |
| 多 Agent / 子 Agent | **NOT VERIFIED** | 当前是单编排器，未实现角色分工。 |
| 澄清提问与人工接管 | **NOT VERIFIED** | 证据不足时返回明确停止原因，但未实现交互澄清。 |
| Graph RAG 工具集成 | **NOT VERIFIED** | 等待 P5。 |
| Agent 前端界面 | **NOT VERIFIED** | 等待 P9 接入真实 API。 |

## 5. 风险与回滚

- Agent 必须保留证据停止条件，禁止无证据生成 LLM 答案；无证据时直接返回明确文案，测试已覆盖。
- 工具调用复用现有检索 scope，避免 Agent 越权读取知识库。
- 若真实 LLM 提供方异常，API 返回显式 FAIL/BLOCKED，不返回伪造回答。
- 回滚方式：删除本阶段新增文件与路由注册，恢复到 `d0d18e4`。

## 6. 结论

P4 的受约束 Agentic RAG 基础能力已实现并通过本地集成验证：**PASS / PARTIAL**。真实 LLM 答案、LLM 规划、记忆、多 Agent、澄清和前端能力仍为 **BLOCKED / NOT VERIFIED**。
