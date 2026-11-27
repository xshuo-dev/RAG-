# RAG Studio V2 可观测性与审计

- 文档版本：V2-DRAFT-1
- 覆盖阶段：P7 Observability（P0/P1 开始埋点，持续到 P10）
- 状态：P7 本地观测基础已实施
- 实施状态：**PASS（本地）/ PARTIAL（持久化与多实例）/ BLOCKED（真实成本）**
- 当前约束：告警、Dashboard、多实例聚合留待 P8/P9/P10

## 0. P7 实施快照（2026-11-27）

| 能力 | 状态 | 实现 |
|---|---|---|
| JSON 日志 | **PASS** | `app/observability/logs.py` |
| request/trace/span | **PASS** | ContextVar + 中间件 + 响应头 |
| HTTP/检索/缓存/LLM 指标 | **PASS** | `app/observability/metrics.py` |
| Prometheus | **PASS** | `GET /metrics`（admin） |
| 内存 Trace | **PASS** | `GET /api/traces/{trace_id}` |
| 持久化审计 | **PASS** | `audit_events` + 迁移 `0003_observability` |
| 审计查询 | **PASS** | `GET /api/audit/events` |
| 真实 token/成本 | **BLOCKED** | 无真实 LLM 凭据 |
| 告警/Dashboard/多实例 | **NOT VERIFIED** | 后续阶段 |

实现说明与验证证据见 `reports/P7_OBSERVABILITY_REPORT.md`。

## 1. 阶段目标

| 目标 | 状态 | 验收方向 |
|---|---|---|
| 结构化日志 | **NOT VERIFIED** | 统一字段、request_id、错误码 |
| 指标 | **NOT VERIFIED** | API、检索、重排、模型、任务、成本 |
| 分布式追踪 | **NOT VERIFIED** | 全链路阶段 span |
| RAG 质量观测 | **NOT VERIFIED** | 召回、引用、拒答、证据覆盖 |
| 审计 | **NOT VERIFIED** | 登录、上传、删除、权限、导出 |
| 告警 | **NOT VERIFIED** | 5xx、超时、失败、成本、引用缺失 |
| Dashboard | **NOT VERIFIED** | 运维、质量、成本 |

## 2. 现状分析

| 能力 | 现状 | 状态 |
|---|---|---|
| 应用日志 | Uvicorn/FastAPI 默认日志 | **PARTIAL** |
| 请求关联 | 无 request_id/trace_id | **FAIL** |
| 指标 | 管理端数据库计数 | **PARTIAL** |
| 分布式追踪 | 无 | **FAIL** |
| 外部调用观测 | 无 | **FAIL** |
| RAG 阶段观测 | 无 | **FAIL** |
| 审计日志 | 无 | **FAIL** |
| 告警 | 无 | **FAIL** |
| 成本观测 | 无 | **FAIL** |
| 数据留存策略 | 无 | **FAIL** |

当前“使用统计”只有文档/用户/会话/消息/缓存命中计数，不能等同于可观测性。

## 3. 目标架构

```mermaid
flowchart TB
    API[API / BFF] --> OTEL[OpenTelemetry SDK]
    ING[Ingestion Worker] --> OTEL
    RET[Retrieval] --> OTEL
    RERANK[Rerank] --> OTEL
    LLM[LLM Gateway] --> OTEL
    EVAL[Evaluation] --> OTEL
    OTEL --> LOGS[Logs]
    OTEL --> METRICS[Metrics]
    OTEL --> TRACES[Traces]
    LOGS --> STORE[Observability Store]
    METRICS --> STORE
    TRACES --> STORE
    STORE --> DASH[Dashboards]
    STORE --> ALERT[Alerting]
    API --> AUDIT[Audit Store]
    ING --> AUDIT
```

## 4. 日志规范

### 4.1 必填字段

| 字段 | 说明 | 状态 |
|---|---|---|
| `timestamp` | ISO 8601 UTC | **NOT VERIFIED** |
| `level` | DEBUG/INFO/WARN/ERROR | **NOT VERIFIED** |
| `service` | api/ingest/retrieval/agent/eval | **NOT VERIFIED** |
| `environment` | dev/staging/prod | **NOT VERIFIED** |
| `request_id` | 请求关联 | **NOT VERIFIED** |
| `trace_id` / `span_id` | 分布式追踪 | **NOT VERIFIED** |
| `workspace_id` | 租户（脱敏/哈希按策略） | **NOT VERIFIED** |
| `user_id` | 用户（按隐私策略） | **NOT VERIFIED** |
| `route` | API 路由模板，不含参数值 | **NOT VERIFIED** |
| `status_code` | HTTP 状态 | **NOT VERIFIED** |
| `latency_ms` | 延迟 | **NOT VERIFIED** |
| `error_code` | 稳定错误码 | **NOT VERIFIED** |
| `stage` | parse/retrieve/rerank/generate/tool | **NOT VERIFIED** |

### 4.2 禁止记录

| 内容 | 状态 | 规则 |
|---|---|---|
| API Key | **NOT VERIFIED** | 永不记录 |
| JWT/密码 | **NOT VERIFIED** | 永不记录 |
| 完整个人敏感信息 | **NOT VERIFIED** | 脱敏/哈希 |
| 未压缩的大段原文 | **NOT VERIFIED** | 可记录 ID/摘要 |
| 供应商完整异常体 | **NOT VERIFIED** | 脱敏后记录错误码 |

## 5. 指标规范

### 5.1 API

| 指标 | 类型 | 状态 |
|---|---|---|
| 请求总数 | Counter | **NOT VERIFIED** |
| 5xx/4xx | Counter | **NOT VERIFIED** |
| 延迟 P50/P95/P99 | Histogram | **NOT VERIFIED** |
| 活跃请求 | Gauge | **NOT VERIFIED** |
| SSE 活跃连接 | Gauge | **NOT VERIFIED** |
| SSE 首 token 延迟 | Histogram | **NOT VERIFIED** |
| SSE 异常断开 | Counter | **NOT VERIFIED** |

### 5.2 Ingestion

| 指标 | 类型 | 状态 |
|---|---|---|
| 队列深度/年龄 | Gauge | **NOT VERIFIED** |
| 任务成功率 | Counter | **NOT VERIFIED** |
| 各阶段耗时 | Histogram | **NOT VERIFIED** |
| 失败/重试/死信 | Counter | **NOT VERIFIED** |
| 解析覆盖率/空页率 | Gauge/Histogram | **NOT VERIFIED** |
| OCR 置信度 | Histogram | **NOT VERIFIED** |
| Embedding token/调用数 | Counter | **NOT VERIFIED** |

### 5.3 Retrieval / Rerank / LLM

| 指标 | 类型 | 状态 |
|---|---|---|
| 检索候选数 | Histogram | **NOT VERIFIED** |
| Dense/Sparse/Graph 延迟 | Histogram | **NOT VERIFIED** |
| 融合/去重后数量 | Histogram | **NOT VERIFIED** |
| Rerank 前后排名变化 | Histogram | **NOT VERIFIED** |
| Rerank 失败/降级 | Counter | **NOT VERIFIED** |
| LLM 首 token/总延迟 | Histogram | **NOT VERIFIED** |
| 输入/输出 token | Counter | **NOT VERIFIED** |
| 模型错误码 | Counter | **NOT VERIFIED** |
| 估算成本 | Counter | **NOT VERIFIED** |

### 5.4 质量指标

| 指标 | 状态 | 说明 |
|---|---|---|
| 引用覆盖率 | **NOT VERIFIED** | 应引用陈述中有引用比例 |
| 引用支持率 | **NOT VERIFIED** | 引用确实支持陈述 |
| 无证据拒答率 | **NOT VERIFIED** | 正确拒答 |
| 缓存命中率 | **NOT VERIFIED** | 按版本/租户 |
| 上下文利用率 | **NOT VERIFIED** | 被使用证据比例 |
| 检索零结果率 | **NOT VERIFIED** | 按知识域 |

## 6. 分布式追踪

### 6.1 Span 层级

```text
request
├── auth
├── query_understand
├── retrieval.dense
├── retrieval.sparse
├── retrieval.fuse
├── rerank.primary
├── rerank.fallback (if any)
├── context.build
├── agent.plan
├── agent.tool
├── llm.stream
└── citation.validate
```

| 要求 | 状态 |
|---|---|
| Span 记录输入摘要、输出计数、错误码 | **NOT VERIFIED** |
| 外部供应商调用单独 span | **NOT VERIFIED** |
| 不记录密钥和完整敏感文本 | **NOT VERIFIED** |
| 采样策略可配置 | **NOT VERIFIED** |
| 失败请求保留足够 trace | **NOT VERIFIED** |
| 评测/生产可关联 | **NOT VERIFIED** |

## 7. 审计日志

| 事件 | 必填数据 | 状态 |
|---|---|---|
| 登录成功/失败 | user、IP、UA、结果、请求 ID | **NOT VERIFIED** |
| 管理员初始化/改密 | actor、时间、结果 | **NOT VERIFIED** |
| 文档上传 | actor、workspace、doc/version、hash | **NOT VERIFIED** |
| 文档发布/删除/回滚 | actor、对象、原因、结果 | **NOT VERIFIED** |
| 权限变更 | actor、目标、前后差异 | **NOT VERIFIED** |
| 导出 | actor、范围、目的、结果 | **NOT VERIFIED** |
| 配置变更 | actor、键（脱敏）、版本 | **NOT VERIFIED** |
| 评测运行 | actor/系统、数据集、快照、结果 | **NOT VERIFIED** |

审计日志要求：

- **NOT VERIFIED**：只追加、不可由业务用户修改。
- **NOT VERIFIED**：按合规期限保留。
- **NOT VERIFIED**：与普通应用日志分离。
- **NOT VERIFIED**：支持按租户/事件/时间检索。

## 8. SLO 与告警

以下为初始建议，最终阈值由项目负责人批准。

| SLO | 建议 | 状态 |
|---|---|---|
| API 可用性 | 99.9% | **NOT VERIFIED** |
| 非模型 API P95 | < 500 ms | **NOT VERIFIED** |
| 检索 P95 | < 500 ms | **NOT VERIFIED** |
| 5xx 率 | < 0.5% | **NOT VERIFIED** |
| 解析任务成功率 | > 99% | **NOT VERIFIED** |
| 引用缺失率 | < 1% | **NOT VERIFIED** |
| 队列年龄 P95 | < 10 min | **NOT VERIFIED** |
| TTFT | 按区域/模型基线化 | **NOT VERIFIED** |

告警必须包含：

| 项目 | 状态 |
|---|---|
| 告警名称/级别 | **NOT VERIFIED** |
| 触发条件与持续时间 | **NOT VERIFIED** |
| 影响范围 | **NOT VERIFIED** |
| 关联 Dashboard/Runbook | **NOT VERIFIED** |
| 通知渠道与升级路径 | **NOT VERIFIED** |

## 9. 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P7-01 | 统一日志 schema 与 middleware | P0 | **NOT VERIFIED** |
| P7-02 | request_id/trace_id 注入 | P7-01 | **NOT VERIFIED** |
| P7-03 | OpenTelemetry SDK 接入 | P7-02 | **NOT VERIFIED** |
| P7-04 | API/任务/RAG 阶段指标 | P7-03 | **NOT VERIFIED** |
| P7-05 | 外部供应商 span/指标 | P7-03 | **NOT VERIFIED** |
| P7-06 | 审计日志存储与查询 | P1 | **NOT VERIFIED** |
| P7-07 | Dashboard | P7-04 | **NOT VERIFIED** |
| P7-08 | 告警与 Runbook | P7-07 | **NOT VERIFIED** |
| P7-09 | 隐私/留存/采样策略 | P1 | **NOT VERIFIED** |
| P7-10 | 质量/成本报告 | P6/P7-04 | **NOT VERIFIED** |

## 10. 预计文件变更清单

仅为设计预估，未实施。

| 区域 | 预计文件/目录 | 状态 |
|---|---|---|
| 可观测基础设施 | `backend/app/observability/` | **NOT VERIFIED** |
| 中间件 | `backend/app/middleware/` | **NOT VERIFIED** |
| 审计 | `backend/app/audit/` | **NOT VERIFIED** |
| 配置 | `backend/app/core/observability_config.py` | **NOT VERIFIED** |
| Dashboard/告警 | `deploy/observability/` | **NOT VERIFIED** |
| 测试 | `backend/tests/observability/` | **NOT VERIFIED** |

## 11. 测试计划

| 测试 | 证据 | 状态 | 验收 |
|---|---|---|---|
| 日志字段单元 | `EV-M` | **NOT VERIFIED** | 不含密钥/敏感值 |
| 请求关联集成 | `EV-I` | **NOT VERIFIED** | 日志/trace 可串联 |
| 指标暴露 | `EV-I` | **NOT VERIFIED** | 关键指标存在且类型正确 |
| 外部失败 trace | `EV-S` | **NOT VERIFIED** | 超时/429 可定位 |
| 审计不可变 | `EV-I` | **NOT VERIFIED** | 业务用户无法改写 |
| 告警触发 | `EV-I` | **NOT VERIFIED** | 测试环境触发并恢复 |
| 真实供应商观测 | `EV-R` | **BLOCKED** | 凭据批准 |
| 成本准确性 | `EV-R` | **BLOCKED** | 真实调用账单对比 |

## 12. 验收条件

| 条件 | 状态 | 门禁 |
|---|---|---|
| 全链路可追踪 | **NOT VERIFIED** | API 到 LLM 每阶段有 trace |
| 错误可分类 | **NOT VERIFIED** | 稳定错误码 |
| 审计可查询 | **NOT VERIFIED** | 关键操作完整 |
| 告警可执行 | **NOT VERIFIED** | 关联 Runbook |
| 无敏感泄漏 | **NOT VERIFIED** | 日志/指标/trace 审计通过 |
| 成本可核对 | **NOT VERIFIED** | 与供应商账单抽样一致 |
| 质量可观测 | **NOT VERIFIED** | 引用/拒答/召回有指标 |

## 13. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 日志泄漏敏感信息 | **NOT VERIFIED** | 字段白名单/脱敏 | 关闭高敏字段采集 |
| 观测开销过高 | **NOT VERIFIED** | 采样/异步导出 | 降低采样 |
| 告警噪声 | **NOT VERIFIED** | 阈值/抑制/分级 | 静默并回到人工 |
| trace 不完整 | **NOT VERIFIED** | 契约测试/关联 ID | 回退基础日志 |
| 审计存储丢失 | **NOT VERIFIED** | 只追加/备份 | 停止高风险操作 |
| 成本统计不准 | **NOT VERIFIED** | 账单对账 | 标记估算值 |

## 14. 结论

**PASS**：日志、指标、追踪、审计、SLO、告警和验收边界已完成设计。

**FAIL**：当前没有专业级可观测与审计能力。

**BLOCKED**：真实供应商和真实成本观测缺少凭据/账单。

**NOT VERIFIED**：P7 未开始，不得把默认控制台日志写成可观测性完成。
