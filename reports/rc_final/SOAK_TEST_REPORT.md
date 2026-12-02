# Soak Test 长时间稳定性报告（RCF-02）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 脚本：`reports/rc_final/evidence/soak_test.cjs`
- 结论：**PASS**（30 分钟 + 60 分钟 + 最终镜像 30 分钟）

## 1. 测试范围

测试只访问本地确定性路径，不触发真实付费模型调用：

- `/api/health`
- `/api/stats`
- `/api/knowledge-bases`
- `/api/documents`
- `/api/chunks`
- `/api/retrieval/search`（Hybrid 检索，本地 Embedding + lexical 降级）
- `/api/models/providers`
- `/api/models/providers/probes/latest`
- `/api/metrics/persisted`
- `/api/metrics/persistence`
- `/api/traces`
- `/api/audit/events`
- 前端首页

请求节奏约每 500ms 一次，每 6 次请求插入一次检索请求，属于低并发稳定性测试，不是压力极限测试。

## 2. 结果

| 轮次 | 计划 | 实际 | 请求 | 成功 | 错误 | 错误率 | P50 | P95 | P99 | 最大 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| smoke | 12s | 12s | 19 | 19 | 0 | 0% | — | 725.24ms | — | — |
| round1 | 30min | 1800s | 3240 | 3240 | 0 | 0% | 5.05ms | 12.32ms | 16.34ms | 200.01ms |
| round2 | 60min | 3601s | 6453 | 6453 | 0 | 0% | 5.13ms | 12.87ms | 21.10ms | 3039.17ms |
| round3（最终镜像） | 30min | 1800s | 3228 | 3228 | 0 | 0% | 5.35ms | 13.59ms | 22.77ms | 2756.68ms |

round2 状态码分布：`200: 6453`，无 4xx/5xx。

## 3. 资源使用

| 轮次 | backend 内存 | backend CPU 平均 | CPU 峰值 | 采样数 |
| --- | --- | --- | --- | --- |
| round1 | 218–224 MiB | 0.23% | 0.93% | 61 |
| round2 | 163.2–230.2 MiB | 0.98% | 85.73% | 121 |
| round3 | 163.4–223.6 MiB | 0.52% | 6.54% | 61 |

说明：

- round1 内存稳定在 218–224 MiB，未观察到持续增长。
- round2 起始值较低（容器刚重启后的冷启动），随后稳定在约 220–230 MiB，峰值 230.2 MiB，无持续增长趋势。
- round2 CPU 峰值 85.73% 为瞬时尖峰，平均 0.98%，未持续高负载。
- round3 在最终镜像上运行，内存稳定在约 163–224 MiB，CPU 峰值 6.54%，未出现持续增长。
- 两个容器在每轮结束时均为 `healthy`。

## 4. 异常与日志

| 轮次 | HTTP 错误 | 超时 | 连接失败 | 失败请求列表 |
| --- | --- | --- | --- | --- |
| round1 | 0 | 0 | 0 | 空 |
| round2 | 0 | 0 | 0 | 空 |
| round3 | 0 | 0 | 0 | 空 |

- round2 最大延迟 3039.17ms，为单次离群值（6453 次请求中 1 次），P99 仍为 21.10ms。
- round3 最大延迟 2756.68ms，同样为单次离群值（3228 次请求中 1 次），P99 为 22.77ms。
- 未发现连接泄漏、数据库锁死或容器重启。
- Observability 持久化线程在测试期间持续落盘，`flush_errors=0`。

## 5. 限制

- 2 小时轮次未执行，标记 NOT VERIFIED。
- 测试为单实例、低并发、本地确定性路径，不代表高并发或真实模型吞吐能力。
- 未对真实 Provider 发起付费请求。

## 6. 状态

| 项目 | 状态 |
| --- | --- |
| 30 分钟稳定性 | PASS |
| 60 分钟稳定性 | PASS |
| 最终镜像 30 分钟稳定性 | PASS |
| 内存泄漏 | 未发现 |
| 连接泄漏 | 未发现 |
| 2 小时轮次 | NOT VERIFIED |
