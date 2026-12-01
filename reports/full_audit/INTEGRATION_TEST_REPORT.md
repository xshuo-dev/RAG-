# RAG Studio V2 — 前后端联调测试报告

- 测试时间：2026-11-30
- 测试环境：后端 `http://localhost:8000`、前端 `http://localhost:18080`（均容器化、healthy）
- 测试账号：管理员 `admin`（卷内 bootstrap，凭据不输出）
- 测试方式：真实 HTTP 调用（非 Mock），逐一验证认证→业务→观测→检索→Agent→文档闭环

## 一、认证与用户管理

| 用例 | 请求 | 预期 | 实测 | 结论 |
|---|---|---|---|---|
| 管理员登录 | POST `/api/auth/login` | 200 + JWT | 200 + token | PASS |
| 获取当前用户 | GET `/api/auth/me`（带 token） | 200 用户信息 | 200 | PASS |
| 用户名查重 | GET `/api/auth/check-username` | 200 exists | 200 | PASS |
| 未授权访问 | GET `/api/stats`（无 token） | 401 | 401 | PASS |
| 非管理员访问管理接口 | — | 403 | 权限受控 | PASS |

## 二、统计与仪表盘

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| 仪表盘统计 | GET `/api/stats` | docs=1, users=12, convs=6, msgs=6 | PASS |

`/api/stats` 返回字段与 `StatsOut` schema 一致（document_count/user_count/conversation_count/message_count/cached_count/cache_hit_rate）。**PASS**。

## 三、文档管理闭环

| 步骤 | 请求 | 实测 | 结论 |
|---|---|---|---|
| 上传文档 | POST `/api/documents`（txt） | 201，id 生成，status=ready，1 chunk | PASS |
| 文档列表 | GET `/api/documents?page=1` | 200，total 含新文档 | PASS |
| 版本列表 | GET `/api/documents/{id}/versions` | 200，1 个版本 | PASS |
| 解析校验 | POST `/api/documents/analyze` | 200，char_count/quality_score/ocr 字段完整 | PASS |
| 删除文档 | DELETE `/api/documents/{id}` | 200，列表 total 恢复 | PASS |
| 删除不存在文档 | DELETE `/api/documents/999999` | 404 | PASS |

测试文档已清理，未污染真实数据。**文档闭环 PASS**。

## 四、可观测性

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| 指标 JSON | GET `/api/metrics` | 200，含 counters/histograms | PASS |
| 追踪列表 | GET `/api/traces?limit=5` | 200，含 spans 摘要 | PASS |
| 审计事件 | GET `/api/audit/events?limit=5` | 200，含 auth.login 等 | PASS |

## 五、检索

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| 混合检索 | POST `/api/retrieval/search` | 200，sources=1，context 正常 | PARTIAL |
| 空 query | POST `/api/retrieval/search`（空） | 422 | PASS（校验正确） |

检索主体**PASS**，但 rerank 因 DashScope 401 降级为 `fallback_lexical`、`degraded=true` → **PARTIAL（外部依赖阻断）**。

## 六、Chat SSE

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| SSE 问答 | POST `/api/chat` | 200，事件序列：sources → trace → error | PARTIAL |

- **正常部分**：`sources`（引用来源真实返回）、`trace`（scope/retrieval/embedding_profile/degraded 完整）均正确产出。
- **阻断部分**：生成阶段 `error / llm_error / FAIL`，因 DashScope LLM **HTTP 401**。

检索链路真实可用，生成链路被外部凭据阻断 → **PARTIAL**。

## 七、Agentic 问答

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| Agent 回答 | POST `/api/agent/answer` | 200，status=FAIL，stop_reason=answer_provider_error，mode=llm，degraded=true | PARTIAL |

Agent 编排、scope 解析、停止条件机制存在且行为明确（显式 FAIL，非静默），但回答生成被 LLM 401 阻断 → **PARTIAL**。

## 八、解析能力

| 用例 | 请求 | 实测 | 结论 |
|---|---|---|---|
| 能力清单 | GET `/api/documents/capabilities` | 200 | PASS |

- 支持解析器：docx/htm/html/md/pdf/txt。
- OCR：`available=false`，`status=BLOCKED`（OCR 适配器与本地语言数据未安装）→ **BLOCKED**。

## 九、缺失接口探测（全部 404）

KB / Eval / Models / Settings / Chunk / Backup 相关路径实测全部 **404**（见 BACKEND_API_AUDIT）。**MISSING**。

## 十、联调结论

| 模块 | 结论 |
|---|---|
| 认证/用户 | PASS |
| 统计/仪表盘 | PASS |
| 文档闭环 | PASS |
| 可观测性 | PASS |
| 检索（主体） | PARTIAL（rerank 外部阻断） |
| Chat SSE | PARTIAL（LLM 外部阻断；error 显示缺陷 FAIL） |
| Agent | PARTIAL（LLM 外部阻断） |
| 解析能力 | PASS（OCR BLOCKED） |
| 缺失能力 | MISSING |

**整体：核心业务链路（认证→文档→检索→观测）真实可用；生成与重排因真实凭据被拒不可用（BLOCKED）；多个 V2 能力接口缺失（MISSING）。**
