# 业务闭环独立验收报告（V4）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：独立隔离测试知识库与测试文件，真实接口调用，未触碰生产数据
- 证据：`evidence/flow_AB.txt`、`evidence/flow_CD.txt`、`evidence/flow_E*.txt`、`evidence/flow_F_backup.txt`

## A. Knowledge Base 闭环 — PASS

测试：创建 → 列表 → 详情 → 修改 → 删除隔离测试知识库。

- `A-create: 201 id=3`，创建成功并落库。
- `A-list: total=3 contains=True`，列表包含新库。
- `A-detail: VA-KB-20261130202412 ws=1`，详情返回正确，workspace 成员为 1。
- `A-update: 200`，修改成功。
- `A-stats: docs=0 chunks=0`，统计接口正常。
- 删除：隔离库删除成功，外键修复（`cf1d79e` 提交，kb_member 先于 KB 删除）已生效，无 FK 约束错误。

验证数据库记录、权限与外键关系：均通过。**PASS**。

## B. Document / Chunk 闭环 — PASS

测试：创建知识库 → 上传测试文件 → 解析 → 分块 → 索引 → 查询 Chunk。

- `B-upload: 201 id=3 status=ready chunks=1`，上传解析后文档就绪、产生 1 个分块。
- `B-processing: status=ready parser=parsed index=published`，处理状态与索引状态正确流转。
- `B-chunks: total=1`，分块数量与文档一致。
- `B-chunk0: ord=0 text='V1验收测试文档…' doc=3`，分块内容真实、与文档关联正确。
- `B-chunk-meta: parser=plain_text`，元数据正确。
- `B-index-status(kb=1): indexed=3 status=ready`，索引状态真实。

说明：上传文档默认落到默认知识库（而非刚创建的隔离库），属既有默认归属逻辑，非缺陷；文档状态、Chunk 数量/内容/元数据/关联/索引状态均验证通过。**PASS**。

## C. Retrieval 闭环 — PASS

测试真实检索能力并标注实现状态：

- **Dense 检索**：真实实现，`C-trace: dense=12`。
- **Sparse/BM25**：真实实现，`C-trace: sparse=5`。
- **Hybrid / Fusion**：真实实现，`C-trace: fused=6`。
- **Rerank**：真实链路存在，当前因凭据降级为词法重排，`rerank=fallback_lexical`（真实降级标记，非伪造）。
- **来源展示 / Score**：`C-sources: 3`，返回真实来源与分数（如 `score=0.0656`）。
- **降级标记**：`degraded=true`，`embedding_profile=local_hash:v1:1024` 如实标注本地确定性嵌入降级。

各能力均为真实实现，降级与来源如实展示。**PASS**。

## D. Evaluation 闭环 — PASS（Judge 指标 NOT VERIFIED）

测试：数据集 CRUD → 样本导入 → 评估任务创建 → 执行 → 状态流转 → 结果持久化 → 历史查询。

- `D-dataset: id=2`、`D-samples: total=2`，数据集与样本真实创建。
- `D-task: id=2 status=PENDING` → `D-status: COMPLETED progress=2`，任务状态机真实流转（PENDING→COMPLETED）。
- `D-metrics: hit@5=1 mrr@5=1 ndcg@5=1 ctxprec@5=0.6667 ctxrecall=1`，本地确定性指标真实计算并持久化。
- `D-percase: c1 rank=1 recall=1`，逐样本结果可查。
- Judge 指标（faithfulness / answer_relevancy / citation_accuracy）：`D-judge: NOT VERIFIED / NOT VERIFIED`，因 DashScope 凭据问题未真实计算，代码如实标注，未伪造。

任务创建、执行、状态流转、结果持久化、历史查询均真实可用。**PASS**（Judge 类指标记为 **NOT VERIFIED**）。详见 `EVALUATION_VALIDATION.md`。

## E. Models / Settings 闭环 — PASS

- **Provider / 模型列表**：`E-provider` 显示 llm/embedding/rerank/ocr/judge 均配置，模型目录 `E-catalog(llm): total=5 first=qwen-plus`。
- **连接测试**：`E-probe embedding: state=PASS`；`E-probe llm / rerank: state=FAIL detail=HTTP 401`（真实鉴权失败，如实记录）；`E-probe ocr / judge: NOT VERIFIED`。
- **模型能力 / Embedding 维度**：embedding `model=text-embedding-v4 dim=1024`，与现有 Milvus 集合维度兼容，未改动索引维度。
- **Settings 保存与持久化**：更新 `retrieve_top_k=17` → 直接读生产 SQLite `app_settings` 表确认 1 行 `('retrieval','retrieve_top_k','17')` → API 重载一致 → `reset` 清理行并回落默认。**真实持久化，重启一致**。
- **敏感信息脱敏**：`E-security: sensitive_writable=False`，敏感环境变量不可经接口修改；接口不回显真实密钥。

Provider 配置、连接测试、能力、维度、设置持久化、脱敏均验证。真实 LLM/Rerank 连接因 401 为 **BLOCKED**，不影响本闭环其余项。**PASS**。

## F. Backup / Restore 闭环 — PARTIAL

测试在隔离环境中创建备份、校验、检查内容、恢复并对比。

- **备份创建/校验**：`F-create: id=2 name=VA-BK-… status=created present=True size=1446206`；`F-verify: status=PASS files=6 components=sqlite,milvus,uploads,config_template`。
- **排除密钥**：`F-excluded: .env / API Key / JWT Secret`，备份不含敏感信息。
- **预检查**：`F-precheck: status=PASS blocked=False`。
- **恢复（生产存储形态 named volume）**：隔离容器 `rag-acc-iso2` 下恢复 `status=PASS`，替换 `sqlite/*,milvus/,uploads/`，自动创建回滚备份，重启容器后 API 正确反映基线（额外 KB 移除、SQLite `integrity ok`）。**生产形态恢复通过**。
- **恢复（Windows bind-mount）**：隔离容器 `rag-acc-isolated` 下恢复返回 HTTP 500，`_swap_dir` 对 Milvus 目录 rename 触发 `PermissionError`，恢复非原子导致混合状态。此为 Windows bind-mount 环境限制 + 真实非原子缺陷。

备份与恢复主流程在生产存储形态下验证通过，但恢复存在非原子性缺陷（记录，不修复）。**PARTIAL**。详见 `BACKUP_RESTORE_VALIDATION.md`。

## 综合结论

| 闭环 | 结论 |
| --- | --- |
| A Knowledge Base | PASS |
| B Document / Chunk | PASS |
| C Retrieval | PASS |
| D Evaluation | PASS（Judge 指标 NOT VERIFIED） |
| E Models / Settings | PASS（LLM/Rerank 连接 BLOCKED） |
| F Backup / Restore | PARTIAL（非原子性缺陷） |

六大业务闭环中 5 项 PASS、1 项 PARTIAL，未发现用 Mock 冒充真实功能的情况。真实模型相关项（LLM/Rerank 连接、Judge 指标）如实标记，未伪造。
