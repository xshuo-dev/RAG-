# P17 — LLM Judge 评估引擎（完成报告）

阶段分支：`feat/v2-completion-p17-judge`
基线提交：`a650c27`（P16）

## 目标
实现真实的 LLM Judge 评估引擎，为答案质量类指标提供真实的模型打分，
并与本地确定性检索指标严格区分，杜绝无凭据时伪造 PASS。

## 改造前缺陷
- 评估仅有本地确定性检索指标（hit/mrr/ndcg/context_precision/context_recall/citation）。
- `answer_quality_status` 恒为 BLOCKED / NOT VERIFIED，无真实 Judge 计算能力。
- faithfulness / relevancy / hallucination 等需 LLM 的指标完全缺失。

## 交付内容

### 1. 真实 LLM Judge 引擎（`app/evaluation/judge.py`）
- 覆盖 6 个 Judge 指标：faithfulness、hallucination、answer_relevancy、
  citation_accuracy、context_precision(Judge)、context_recall(Judge)。
- 每个指标带结构化提示词与 `PROMPT_VERSION = judge-v1.0`，版本可追溯。
- 复用 `LLM` 层的 `complete_chat`（含重试与 Token 统计），真实调用、不伪造。
- `JudgeResult` 记录 score/reason/status/error_code/latency/Token/attempts。
- `JudgeCallLog` 记录输入/输出字符数、模型、延迟、Token、状态，供审计回放（不含密钥）。
- 稳健解析 LLM 输出 JSON（兼容代码块包裹），解析失败标记 FAIL，不编造分数。
- 无有效凭据时返回 **BLOCKED**，绝不用本地规则冒充 Judge 结果。

### 2. 集成进评估流程（`app/evaluation/runner.py`）
- `evaluate_dataset(with_judge=True)` 对每个样本调用 `judge_case` 计算 Judge 指标。
- 结果结构新增 `judge_metrics`（聚合分数），与确定性 `metrics` **严格分离**。
- `answer_quality_status` 由真实 Judge 调用结果推导：全 PASS→PASS，全 BLOCKED→BLOCKED，
  部分→PARTIAL，无调用→BLOCKED/NOT VERIFIED。
- 每个 per_case 附 `judge` 明细，含调用留痕。

### 3. 专项测试（`tests/test_judge.py`，6 项）
- 指标目录与提示词完整性。
- 无凭据时 BLOCKED，不伪造分数。
- 受控桩模拟 LLM 输出，验证分数解析（明确为集成测试，非真实调用）。
- 无法解析输出时标记 FAIL。
- judge_case 聚合与状态判定、调用留痕。
- 未知指标抛错。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | PASS |
| 后端全量测试 | `python -m pytest -q` | PASS（170 passed，0 error） |
| Judge 专项测试 | `pytest tests/test_judge.py` | PASS（6 passed） |
| 真实 Judge 探测（无效凭据） | judge_metric faithfulness | FAIL，provider_auth，延迟 198.9ms，无分数 |

真实探测证据（脱敏）：无效 DASHSCOPE_API_KEY 下，Judge 真实调用返回
`status=FAIL, code=provider_auth`，延迟被记录，score 为空，未崩溃、未伪造。

## 附带修复（根因）
- `get_milvus_client()` 的 `@lru_cache` 未按数据库路径分键，进程内只能持有一个客户端。
  迁移测试隔离环境切换 Milvus 路径后触发 Milvus Lite 服务释放，与后续连接产生
  "Too many pings" 竞态，导致 `test_p8_security` 偶发 error。
  **修复**：缓存改为 `_milvus_client_for(path)` 按路径分键，`get_milvus_client()`
  委托到当前配置路径；`backup_service` 恢复后的客户端重建同步改用新函数。
  修复后全量测试稳定 170 passed，0 error。

## 结论
- LLM Judge 引擎与评估集成：**PASS**
- 单元/集成测试与静态检查：**PASS**
- 真实 Judge 调用：**BLOCKED**（DASHSCOPE_API_KEY 无效，401，已如实记录）
- 真实模型下的 Judge 指标质量：**NOT VERIFIED**（需有效凭据后验证）

## 需要用户配置
在 `backend/.env` 填入有效 `DASHSCOPE_API_KEY` 并确保账户开通 `qwen-plus` 及额度后，
运行评估任务即可得到真实的 faithfulness / relevancy / hallucination 等 Judge 分数。