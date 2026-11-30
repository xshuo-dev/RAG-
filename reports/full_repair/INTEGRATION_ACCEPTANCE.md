# 前后端完整联调验收报告

- 状态：**PARTIAL**（流程 A/B/C/E/F/G 通过；流程 D 因 DashScope 401 标记 BLOCKED）
- 分支：`feat/v2-full-product-repair`
- 验证环境：Docker 运行实例（后端 :8000、前端 :18080），真实 SQLite + Milvus Lite，Embedding=local_hash

## 联调方法

使用真实运行服务与真实数据库，以管理员与普通测试账号发起真实 HTTP 请求，仅破坏性操作使用专门测试数据。

## 流程 A：知识库管理 — **PASS**

创建知识库 → 列表 → 详情 → 修改 → 统计 → 索引状态 → 文档列表 → 删除测试知识库。

- 创建 201，列表含新库，详情、修改、统计、索引状态、文档列表均 2xx 且数据一致。
- 删除测试知识库：初次触发外键缺陷（500），修复（`cf1d79e`）后返回 200“知识库已删除”。

## 流程 B：文档处理 — **PASS**

创建知识库 → 上传文档 → 解析 → 分块 → 索引 → 查看 Chunk。

- 上传 `rag_audit_doc.txt`：201，status=ready，chunk_count=4。
- 处理状态：`parser_status=parsed`、`chunk_count=4`、`index_status=published`、`status=ready`。
- Chunk 列表按 document_id 返回 4 条；Chunk 详情与元数据接口正常，含 parser 信息。

## 流程 C：检索 — **PASS**

选择知识库 → 输入问题 → 执行检索 → 展示来源 → 查看分数与 Chunk。

- 查询“七天无理由退货政策”：真实命中目标分块，返回来源与分数。
- trace：dense_hits=10、sparse_hits=3、fused=5、selected=3，`rerank_status=fallback_lexical`、`degraded=true`。
- 混合检索 + 本地词法重排降级链路真实可用。

## 流程 D：Chat — **BLOCKED**（真实 LLM）

新建会话 → 提问 → 检索 → LLM → 流式输出 → 引用 → 历史。

- 检索与引用来源链路真实正常（sources、trace 事件均返回）。
- **LLM 生成因 DashScope 返回 HTTP 401（鉴权失败）而 BLOCKED**。SSE 正确返回结构化 error（`code=provider_auth`，`category=auth`，`status=BLOCKED`），前端显示“模型服务鉴权失败”，不伪装成功回答。
- 未用 Mock 冒充真实模型回答。真实模型链路在凭据有效前无法判定 PASS。

## 流程 E：Evaluation — **PASS**

创建数据集 → 添加/导入样本 → 创建任务 → 执行 → 查看指标 → 查看样本结果。

- 数据集创建、样本批量导入、任务创建（PENDING）→ 启动（RUNNING）→ 完成（COMPLETED，progress=2）。
- 结果：`hit_rate_at_5=1.0`、`mrr_at_5=1.0`、`ndcg_at_5=1.0`、`context_recall=1.0`，per_case 真实命中与延迟。
- Judge 类指标 `answer_quality_status=NOT VERIFIED`、`judge_metrics_status=NOT VERIFIED`，如实标记。

## 流程 F：Models — **PASS**

查看 Provider → 模型 → 配置状态 → 连接测试 → 显示错误或成功。

- Provider 列表、模型目录、配置状态均正常。
- 连接测试（真实最小调用）：LLM=FAIL(401)、Embedding=PASS(本地哈希)、Rerank=FAIL(401，修复后结构化)、OCR=NOT VERIFIED、Judge=NOT VERIFIED。
- 前端展示真实状态，不展示密钥明文。

## 流程 G：Backup — **PASS**

创建备份 → 查看状态 → 校验 → 下载 → 恢复预检查。

- 创建备份 status=created、present=True；校验 status=PASS、files=6、组件 sqlite/milvus/uploads/config_template。
- 恢复预检查 `restore_blocked=True`（正确拦截破坏性恢复，未实际执行恢复）。
- 下载 HTTP 200；备份明确排除 `.env / API Key / JWT Secret`。

## 总结

| 流程 | 结果 |
| --- | --- |
| A 知识库管理 | PASS |
| B 文档处理 | PASS |
| C 检索 | PASS |
| D Chat（真实 LLM） | BLOCKED（DashScope 401） |
| E Evaluation | PASS |
| F Models | PASS |
| G Backup | PASS |

知识库、文档、Chunk、检索业务闭环可运行；Chat 的检索/引用链路可用，但真实 LLM 生成因凭据鉴权失败阻塞。
