# RC Final 阻塞项清单

- 项目：RAG Studio V2
- 更新时间：2026-12-02
- 原则：阻塞项不计入 PASS，不使用 Mock 或本地降级结果冒充真实外部能力。

## 1. 真实外部 AI 能力

| 编号 | 项目 | 状态 | 原因 | 解除条件 |
| --- | --- | --- | --- | --- |
| B-01 | DeepSeek 真实 LLM 生成 | BLOCKED | 账户额度不足，最近 Probe HTTP 402 / `provider_quota` | 账户恢复额度后执行一次最小真实生成 |
| B-02 | DeepSeek 真实 Token usage | NOT VERIFIED | 无成功生成响应，无法获得真实 usage | 同 B-01 |
| B-03 | DashScope Embedding | BLOCKED | `DASHSCOPE_API_KEY` 为空 | 配置有效 Key 并执行最小 Embedding 调用 |
| B-04 | DashScope Rerank | BLOCKED | `DASHSCOPE_API_KEY` 为空 | 配置 Key 后执行真实 Rerank 调用 |
| B-05 | DashScope OCR | BLOCKED | `DASHSCOPE_API_KEY` 为空 | 配置 Key 后用真实扫描件验证 |
| B-06 | LLM Judge 评分 | BLOCKED | 无可用 Judge Provider | 配置 Judge 模型并执行真实评分 |
| B-07 | 成功 Probe 的外部调用路径 | NOT VERIFIED | 当前只有失败 Probe 的真实证据 | 额度/Key 恢复后执行成功 Probe |

## 2. 工程验证

| 编号 | 项目 | 状态 | 原因 |
| --- | --- | --- | --- |
| B-08 | 2 小时 Soak | NOT VERIFIED | 本轮执行 30 分钟 + 60 分钟，未执行 2 小时轮次 |
| B-09 | 生产环境部署验证 | NOT VERIFIED | 本轮仅本地 Docker 候选环境，未部署外部生产 |
| B-10 | 多副本/多 worker 指标持久化 | NOT VERIFIED | 当前实现为单进程后台线程 |
| B-11 | HTTPS/TLS 与生产安全头 | PARTIAL | 本地候选环境未启用 TLS，需反向代理层配置 |

## 3. 不计入 PASS 的说明

- `local_hash` Embedding 属于本地确定性能力，不是云端语义 Embedding。
- `lexical` Rerank 是降级路径，不是真实 cross-encoder 重排。
- 本地确定性 Evaluation 指标真实计算，但不等于 LLM Judge 质量评估。
- 前端展示的 Provider 状态来自配置与 Probe 记录，不代表真实生成成功。
