# P15 — Provider 诊断与验证体系（完成报告）

阶段分支：`feat/v2-completion-p15-provider`
基线提交：`feb8565`（P14）

## 目标
建立统一 Provider 诊断状态机与真实调用验证能力，为 LLM/Embedding/Rerank/OCR/Judge
提供可观测的状态、延迟、错误分类、降级标记与最近验证时间，绝不伪造真实调用。

## 交付内容

### 1. 统一 Provider 状态机（`app/services/provider_gateway.py`）
- `ProviderStatus` 扩展字段：`latency_ms`、`error_code`、`error_category`、
  `degraded`、`degradation_note`、`last_verified`。
- 状态集合：`NOT VERIFIED / CONFIGURED / CONNECTED / AUTHENTICATED / AVAILABLE /
  PASS / DEGRADED / BLOCKED / FAIL`。
- 本地算法能力（`local_hash` / `lexical`）明确标注 `degraded=True` 且
  `degradation_note` 说明"模拟/确定性降级，非真实云端模型"，不冒充语义模型。
- 每次真实探测记录延迟、错误码、错误分类、脱敏文案与验证时间。

### 2. LLM 重试与 Token 统计（`app/services/llm.py`）
- 新增 `LLMCallStats`：provider、model、attempts、latency_ms、prompt/completion/total
  tokens、degraded、last_error_code、finished。
- 对瞬时故障（timeout / network / rate_limit / 5xx）做有限次重试
  （`LLM_MAX_ATTEMPTS`、`LLM_RETRY_BACKOFF_SECONDS`，默认 2 次 / 0.5s 退避）。
- 鉴权类错误（401/403）不重试；流式已产出后不重试，避免重复输出。
- `stream_chat` / `complete_chat` 接受 `stats` 参数，解析真实 `usage`。

### 3. 配置项（`app/core/config.py`、`backend/.env.example`）
- `LLM_MAX_ATTEMPTS=2`、`LLM_RETRY_BACKOFF_SECONDS=0.5`，附说明。

### 4. 接口透传（`app/schemas/management.py`、`app/api/models.py`）
- `ProviderOut` 暴露新诊断字段。
- 修复 `probe_provider` 缺陷：原先无论结果一律返回 `status="PASS"`，
  现改为返回真实 `status=state`（PASS/FAIL/BLOCKED）。

### 5. Chat 观测（`app/api/chat.py`）
- 收集 `LLMCallStats`，写入 `llm_latency_seconds` / `llm_tokens_total` 指标，
  `done` 事件附带 `llm` 统计对象，供前端与 Agent Trace 观测。

### 6. 缺陷修复（`app/services/provider_errors.py`）
- `user_message(code)` 命中目录时返回元组 `(message, category)`，未命中返回字符串，
  行为不一致。修复为始终返回字符串文案。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 后端全量测试 | `python -m pytest -q` | PASS（160 passed） |
| Ruff | `ruff check app tests` | PASS |
| 真实探测（无效凭据） | provider_gateway.probe_all | PARTIAL（见下） |

真实探测证据（脱敏，见 `evidence/p15_provider_probe.md`）：
- LLM `dashscope` → FAIL，HTTP 401，`provider_auth`，延迟 287.756ms，真实调用失败。
- Rerank `dashscope` → FAIL，HTTP 401，`provider_auth`，延迟 132.652ms，真实调用失败。
- Embedding `local_hash` → PASS，明确标注模拟能力，非真实语义 Embedding。
- OCR / Judge → CONFIGURED，未做真实调用，NOT VERIFIED。

## 结论
- 诊断体系与代码能力：**PASS**
- 单元/集成测试与静态检查：**PASS**
- 真实 LLM / Rerank 调用：**BLOCKED**（DASHSCOPE_API_KEY 无效，401，已如实记录，未伪造）
- Embedding 真实语义调用：**BLOCKED**（当前为 local_hash 模拟，非真实模型）
- OCR / Judge 真实调用：**NOT VERIFIED**

## 需要用户配置（DashScope 控制台）
1. 登录阿里云百炼控制台 https://bailian.console.aliyun.com/
2. 创建 API-KEY，复制完整密钥，写入 `backend/.env` 的 `DASHSCOPE_API_KEY`。
3. 确认账户已开通 `qwen-plus`、`text-embedding-v4`、`gte-rerank-v2` 模型权限且有额度。
4. 配置完成后重新运行 `/api/models/providers/probe` 或调用探测，验证转 PASS。