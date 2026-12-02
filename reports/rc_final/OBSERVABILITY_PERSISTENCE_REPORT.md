# Observability 指标持久化报告（RCF-01）

- 项目：RAG Studio V2
- 分支：`fix/v2-provider-no-credit-mode`
- 基线提交：`5c64904`，实现提交：`6e99cfb`
- 执行时间：2026-12-02
- 结论：**PASS（本地环境）**

## 1. 问题

Probe 历史已落库，但 HTTP 计数、模型生成计数、Token、延迟等 Observability 指标仅存在于进程内存，
backend 重启后归零，无法支撑生产候选版本的运行观测。

## 2. 实现方案

新增 Alembic 迁移 `0008_metric_persistence`，创建两张表：

| 表 | 作用 |
| --- | --- |
| `metric_series` | 每个 `(name, labels)` 的最新累计值，用于重启恢复 |
| `metric_samples` | 低频历史采样，用于时间范围查询 |

后台线程按固定周期工作：

- 每 `15s` 将发生变化的序列 upsert 到 `metric_series`，避免每请求同步写库。
- 每 `300s` 写入一次 `metric_samples` 历史采样。
- 默认保留 `7` 天，过期采样由后台清理。
- 启动时从 `metric_series` 恢复计数器与直方图，重启后累计值不归零。

涉及文件：

- `backend/app/models/metrics.py`
- `backend/app/observability/persistence.py`
- `backend/migrations/versions/0008_metric_persistence.py`
- `backend/app/api/observability.py`
- `backend/tests/test_metrics_persistence.py`
- `frontend/src/api/observability.js`
- `frontend/src/views/ObservabilityView.vue`

## 3. API

| 接口 | 用途 |
| --- | --- |
| `GET /api/metrics/persisted` | 查询已持久化序列，可按 provider/model/capability/status 过滤 |
| `GET /api/metrics/history` | 按时间范围查询历史采样 |
| `GET /api/metrics/persistence` | 持久化线程状态、序列数、采样数、落盘次数与错误数 |

## 4. 数据口径

- 多条历史采样不可相加作为总量，总量以 `metric_series` / 恢复后的累计值为准。
- Provider 未返回真实 usage 时，Token 保持 `UNKNOWN/null`，不转换为 `0`。
- Cached Token 未提供时保持 `UNKNOWN/null`。
- Probe 与用户模型生成分开计数，Probe 不计入生成请求数。
- 成本区分实际成本与估算成本；无单价时为 `UNKNOWN`，不虚构金额。
- 失败请求不重复计费。

## 5. 验证记录

### 5.1 单元测试

`backend/tests/test_metrics_persistence.py`：6 项通过（包含重启恢复、Probe 隔离、UNKNOWN 语义、历史查询）。

### 5.2 真实重启验证

| 阶段 | HTTP 持久化累计 | 序列数 | 采样数 |
| --- | --- | --- | --- |
| 重启前 | 6.0 | 7 | 2 |
| 重启后 | 16.0 | 13 | 15 |

- `restored_ok=true`，`series_kept=true`。
- 重启后计数从 6 恢复并继续累加，未归零。
- 证据：`reports/rc_final/evidence/metrics_before_restart.json`、`metrics_after_restart.json`。

### 5.3 Soak 期间累计

Soak 期间序列数、采样数、HTTP 累计持续增长，`flush_errors=0`，说明后台落盘线程长期运行稳定。

| 时点 | series | samples | flush_count | flush_errors |
| --- | --- | --- | --- | --- |
| round2 结束后 | 94 | 2210 | — | 0 |
| round3 期间 | 95 | 2965 | 44 | 0 |

具体数值见 `SOAK_TEST_REPORT.md` 与 `evidence/soak_round*.json`。

### 5.4 前端展示

Observability 页面新增“指标持久化”面板，展示持久化序列、采样、落盘周期、保留天数、最近落盘时间和
持久化 HTTP 累计。最终镜像与前端容器重建后，由 Playwright 重新确认：

- `has_persistence_card=true`
- `has_series_count=true`
- `persistence_api` 返回 series=95 / samples=2775
- 截图：`reports/rc_final/screenshots/12_observability_persistence.png`

## 6. 限制

- 持久化线程为单进程后台线程，适用于当前单实例部署；多 worker/多副本需要改为独立采集或加锁协调。
- SQLite 单文件写入，长期高写入量场景需迁移到专用时序存储。
- 历史采样用于趋势观察，不可用于累计求和。

## 7. 状态

| 项目 | 状态 |
| --- | --- |
| 表结构与迁移 | PASS |
| 后台落盘与恢复 | PASS |
| API 查询 | PASS |
| 单元测试 | PASS |
| 真实重启恢复 | PASS |
| 前端展示 | PASS（最终镜像 Playwright 复核） |
| 多实例扩展性 | NOT VERIFIED |
