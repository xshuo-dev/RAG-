# Rerank 熔断与降级报告

- 日期：2026-12-01
- 实现文件：`backend/app/services/rerank.py`
- 接入点：`backend/app/services/rag_service.py`、`backend/app/services/provider_gateway.py`
- 前端：Models 页面熔断状态与“重置熔断”按钮

## 1. 目标

当 Rerank Provider 已知不可用（401 / 余额不足 / 持续超时）时：

1. 不再对每次检索都请求失败的外部服务；
2. 冷却期内直接使用 `lexical` 降级；
3. 冷却期结束后允许一次半开探测；
4. 支持手动恢复探测；
5. Trace 如实记录降级状态与错误码。

## 2. 状态机

| 状态 | 条件 | 检索行为 |
| --- | --- | --- |
| `closed` | 失败计数 < 阈值 | 正常请求 DashScope Rerank |
| `open` | 失败计数 ≥ 阈值，且仍在冷却期 | 直接 `lexical`，不请求外部服务 |
| `half_open` | 冷却期结束 | 允许一次真实探测：成功 → `closed`，失败 → 重新 `open` |

默认参数（可配置）：

| 参数 | 默认值 |
| --- | --- |
| `RERANK_CIRCUIT_FAILURE_THRESHOLD` | 3 |
| `RERANK_CIRCUIT_COOLDOWN_SECONDS` | 60 |

成功调用会清零失败计数并关闭熔断。

## 3. 检索 Trace 状态

| `rerank_status` | 含义 |
| --- | --- |
| `dashscope` | 真实云端重排成功 |
| `lexical_configured` | 显式配置为本地词法重排（降级能力） |
| `fallback_lexical` | 外部调用失败，本次降级 lexical |
| `fallback_lexical_circuit_open` | 熔断冷却期内，直接 lexical，未发外部请求 |
| `fallback_lexical_provider_blocked` | 凭据/端点缺失，直接 lexical |
| `disabled` | 显式关闭重排，保持原顺序 |
| `none` | 无候选或未执行重排 |

同时新增 `trace.rerank_error`，记录真实错误码（如 `provider_auth`、`provider_quota`）。

## 4. API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/models/providers/rerank/circuit` | 只读熔断状态（不发起外部请求） |
| POST | `/api/models/providers/rerank/reset` | 手动关闭熔断，下一次检索重新真实探测 |

连接测试 `POST /api/models/providers/probe`（`provider_type=rerank`）使用
`force=True`，即使熔断开启也会执行一次真实探测。

## 5. 前端

- Models 页面新增“Rerank 熔断状态”卡片：
  - 状态、失败次数 / 阈值、冷却剩余秒数、错误码、开启时间；
- Rerank 行新增“重置熔断”按钮；
- 状态标签支持 `closed` / `open` / `half_open`。

## 6. 测试证据

命令：

```bash
python -m pytest tests/test_rerank_circuit.py -q
```

结果：`5 passed`

覆盖：

1. 连续失败达到阈值 → 熔断开启；
2. 冷却期内不再请求外部服务（调用计数不增加）；
3. `force=True` 可绕过熔断执行探测；
4. 探测成功 → 熔断关闭；
5. 手动 reset → 状态归零；
6. 冷却期结束 → `half_open` 允许一次尝试。

全部使用受控 HTTP 桩，未产生真实外部调用。

## 7. 限制与风险

| 项目 | 说明 |
| --- | --- |
| 进程内状态 | 熔断状态保存在单进程内存；多 worker 部署时各进程独立计数 |
| 重启清零 | 进程重启后熔断状态清零，需要重新积累失败次数 |
| 真实探测 | 本阶段账户无额度，未对真实 DashScope Rerank 执行探测 |

多 worker 场景如需共享熔断状态，后续可迁移到 Redis 或集中式健康状态，
本阶段不做该重构。
