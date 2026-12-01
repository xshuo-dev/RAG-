# P14 Provider 能力矩阵

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`

## 一、能力矩阵

| 能力 | Provider | 模型 | 配置状态 | 真实调用状态 | 结论 |
| --- | --- | --- | --- | --- | --- |
| LLM | dashscope | qwen-plus | 已配置（Key 无效） | HTTP 401 invalid_api_key | **BLOCKED** |
| Embedding | local_hash | text-embedding-v4（配置） | 已配置（本地） | 确定性哈希，维度 1024 | PASS（本地降级，非语义） |
| Rerank | dashscope | gte-rerank-v2 | 已配置（Key 无效） | HTTP 401，降级 fallback_lexical | **BLOCKED**（真实 Rerank） |
| OCR | dashscope | qwen-plus | 已配置（Key 无效） | 文档解析本地完成，云 OCR 未触发 | NOT VERIFIED |
| Judge | dashscope | qwen-plus | 已配置（Key 无效） | Judge 指标未计算 | NOT VERIFIED |

## 二、真实调用证据

- LLM：`POST /api/agent/answer` 真实触发，`status=FAIL`、`answer=""`、`stop_reason=answer_provider_error`。
- Rerank：真实调用 401，`degraded=true`、`rerank_status=fallback_lexical`。
- 探测接口：`detail=HTTP 401，错误码 provider_auth`（P12 错误分类精确传递）。

## 三、降级透明性

- Embedding 的 local_hash、Rerank 的 fallback_lexical 均为明确标注的确定性降级，**未冒充云端模型**。
- 失败链路如实返回，无伪造回答、Token、延迟。

## 四、解除 BLOCKED 条件

配置有效 `DASHSCOPE_API_KEY` 并重启后端后：

- LLM → 探测 `state=PASS`。
- Rerank → 探测 `state=PASS`，`rerank_status` 变为真实重排。
- Judge → 评估任务计算 Faithfulness / Answer Relevancy / Citation Accuracy。

## 五、结论

代码侧能力完整、错误分类精确、降级透明；真实云端能力因凭据无效 **BLOCKED**。凭据有效前，项目**不构成完整生产就绪**。
