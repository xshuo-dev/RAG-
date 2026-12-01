# MASTER — Provider 能力矩阵

日期：2026-12-01
说明：`CONFIGURED` 仅表示已填写凭据，**不等于**真实调用成功。
真实调用结论来自 P15/P23 的脱敏探测证据。

| 能力 | Provider | 模型 | 维度/版本 | 配置状态 | 真实调用 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| LLM | dashscope | qwen-plus | — | CONFIGURED | HTTP 401 invalid_api_key | **BLOCKED** |
| Embedding（当前） | local_hash | local_hash:v1 | 1024 | PASS(degraded) | 本地确定性哈希，非语义 | **PARTIAL**（模拟能力） |
| Embedding（目标） | dashscope | text-embedding-v4 | 1024 | 未切换 | 未调用 | **BLOCKED** |
| Rerank（云端） | dashscope | gte-rerank-v2 | — | CONFIGURED | HTTP 401 | **BLOCKED** |
| Rerank（降级） | lexical | 规则重排 | — | PASS | 本地真实执行 | **PASS** |
| OCR | dashscope | qwen-vl-plus | — | CONFIGURED | 未做真实图片调用 | **BLOCKED / NOT VERIFIED** |
| Judge | dashscope | qwen-plus | — | CONFIGURED | 无有效凭据，未调用 | **BLOCKED** |

## 证据

- P15：Provider 状态机 + 真实探测，记录 401 与错误分类（`reports/final_completion/P15_provider/`）。
- P23：Provider 状态快照（`P23_e2e/P23_E2E_REPORT.md`）。
- 前端 Models 页展示 provider/model/dimension/state/latency/error/degraded/last_verified。

## 恢复为 PASS 所需外部条件

1. 在 DashScope 控制台获取**有效** API Key（非过期/非删除/有对应模型权限与余额）。
2. 写入 `backend/.env` 的 `DASHSCOPE_API_KEY`（不得提交 Git）。
3. 重启后端后，在 Models 页对 LLM / Embedding / Rerank / OCR / Judge 分别执行连接测试。
4. 云端 Embedding 需按 P16 迁移工具在**备份后**切换，维度保持 1024，禁止混用向量空间。
5. 重新执行 P23 真实 E2E，逐 Provider 记录请求/Trace/Token/延迟。

在上述完成前，任何“真实 AI 能力 PASS”的结论都不成立。
