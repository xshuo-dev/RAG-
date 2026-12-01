# P23 — 独立端到端验证（完成报告）

阶段分支：`feat/v2-completion-p23-e2e`
基线提交：`f98466b`（P22）

## 目标
在**完全隔离**的 SQLite + Milvus 环境中跑通真实业务闭环，逐 Provider 记录
模型/维度/状态，严格区分真实调用、模拟、Mock 与 BLOCKED。

## 隔离方式
- 独立 SQLite（`tmp_path/e2e.db`）与独立 Milvus（`tmp_path/e2e_milvus.db`）。
- 覆盖 `get_db` / `get_current_user`，不使用生产数据库。
- `TestClient` 不触发应用 lifespan，避免对生产库执行迁移/引导。
- 嵌入固定 `local_hash`，重排固定 `lexical`，回答固定 `extractive`，无外部调用。

## E2E 闭环与结果

测试：`backend/tests/test_p23_e2e.py::test_p23_full_chain`（1 passed）

| 步骤 | 接口/组件 | 结果 |
| --- | --- | --- |
| 1 上传→解析→分块→嵌入→索引 | `POST /api/documents` | PASS（status=ready，chunk_count>0） |
| 2 文档列表 | `GET /api/documents` | PASS（total≥1） |
| 3 分块查询 | `GET /api/chunks?document_id=` | PASS（total>0，文本非空） |
| 4 混合检索+lexical 重排 | `POST /api/retrieval/search` | PASS（sources 非空，rerank_status 真实） |
| 5 Agent（抽取式） | `POST /api/agent/answer` | PASS（answer 非空，citations.valid=true） |
| 6 确定性评估 | `evaluate_dataset(with_judge=False)` | PASS（hit_rate/context_recall 真实计算） |

Agent Trace 校验：`trace.tool_calls≥1`，`trace.llm.attempted=false`（未发生 LLM 调用，
如实标记），引用校验 `valid=true`。无虚构 span/token/延迟。

## Provider 矩阵（当前配置状态）

| Provider | 模型 | 维度 | 配置 | 状态 | 真实调用 |
| --- | --- | --- | --- | --- | --- |
| LLM | qwen-plus | — | 已配置 | CONFIGURED | BLOCKED（401 invalid_api_key） |
| Embedding | local_hash（配置名 text-embedding-v4） | 1024 | 已配置 | PASS（degraded） | 真实本地确定性嵌入，**非语义模型** |
| Rerank | gte-rerank-v2 | — | 已配置 | CONFIGURED | BLOCKED（401）；E2E 使用 lexical |
| OCR | qwen-vl-plus（状态显示 qwen-plus） | — | 已配置 | CONFIGURED | BLOCKED（未做真实图片调用） |
| Judge | qwen-plus | — | 已配置 | CONFIGURED | BLOCKED（无有效凭据） |

说明：`CONFIGURED` 仅表示凭据已填写，**不等于真实调用成功**；P15 已记录
DashScope 返回 HTTP 401。Embedding 的 `degraded=true` 正确标注其为模拟能力，
未冒充真实云端嵌入。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| P23 E2E | `pytest tests/test_p23_e2e.py -q` | PASS（1 passed） |
| 后端全量 | `python -m pytest -q` | PASS（184 passed, 6 warnings） |
| 后端 Ruff | `ruff check app tests` | PASS |

## 能力状态

| 能力 | 状态 |
| --- | --- |
| 文档→分块→嵌入→索引→检索→回答→引用 闭环 | PASS（本地嵌入/抽取式） |
| Agent Trace 真实性 | PASS（无 LLM 调用时如实标记） |
| 确定性评估 | PASS |
| 真实 LLM / Rerank / OCR / Judge | BLOCKED（凭据 401） |
| 真实云端 Embedding | BLOCKED（未切换，保持 local_hash） |

## 结论
P23 在隔离环境跑通完整业务闭环，证明工程链路真实可用；所有云端 Provider
因凭据无效保持 BLOCKED，未用 Mock 冒充，未计入 PASS。
