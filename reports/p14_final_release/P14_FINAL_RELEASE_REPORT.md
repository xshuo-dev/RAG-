# P14 最终发布报告

- 时间：2026-12-01
- 项目：RAG Studio V2
- 分支：`release/v2-final-acceptance`
- HEAD：`c3f4920`
- **最终发布结论：CONDITIONAL GO**

## 一、产品功能完成情况

核心产品功能完整：11 个业务页面（Dashboard、Knowledge Bases、Documents、Chunk Explorer、Retrieval Lab、Chat、Agent Trace、Evaluation、Models、Observability、Settings）全部实现并可操作；六大业务闭环（知识库、文档/分块、检索、评估、模型/设置、备份/恢复）真实可用。**PASS**。

## 二、前后端测试结果

- 后端：`pytest` **160 passed**；`ruff` **All checks passed!** **PASS**。
- 前端：ESLint `exit=0`；Vitest **6 passed**；Vite build 成功；Playwright 11 页 **0 控制台错误、0 API 错误**。**PASS**。

## 三、Docker 运行情况

`rag-studio-backend` 与 `rag-studio-frontend` 均 **healthy**；命名卷 `rag-studio-data` 持久化 SQLite、Milvus、uploads、backups；健康检查 200。**PASS**。

## 四、备份恢复可靠性

P11 将恢复重写为 Journal 事务式状态机，覆盖 PREPARE/VALIDATE/SNAPSHOT/QUIESCE/SWITCH/VERIFY/COMMIT/ROLLBACK/RECOVERY；故障注入（切换失败回滚、校验失败回滚、并发保护、崩溃恢复）全通过；named volume 生产形态恢复通过。**PASS**。

## 五、真实 LLM 能力

dashscope/qwen-plus，凭据无效，真实调用 HTTP 401 `invalid_api_key`，接口如实返回 `provider_auth`。**BLOCKED**。

## 六、真实 Embedding 能力

当前为 `local_hash` 确定性降级（维度 1024），非云端语义模型，明确标注。云端 `text-embedding-v4` 迁移方案已制定未执行。**PASS（本地降级）/ 云端 NOT VERIFIED**。

## 七、真实 Rerank 能力

dashscope/gte-rerank-v2，凭据无效 401，降级 `fallback_lexical`，未冒充真实重排。**BLOCKED（真实 Rerank）/ 降级链路 PASS**。

## 八、Judge 能力

dashscope/qwen-plus，凭据无效，Faithfulness / Answer Relevancy / Citation Accuracy 未计算，`judge_metrics_status=NOT VERIFIED`。**NOT VERIFIED**。

## 九、RAG 质量指标

本地确定性指标真实计算：Hit@5=1.0、MRR@5=1.0、NDCG@5=1.0、Context Precision@5=1.0、Context Recall=1.0（2 样本）。**PASS（本地指标）/ Judge 指标 NOT VERIFIED**。

## 十、Agent Trace

真实请求生成 6 span，检索/图谱/规划真实执行，LLM span 如实记录 `ERROR / ProviderHTTPError: provider_auth`，无虚构 Token/延迟/回答。**PASS**。

## 十一、安全审计

认证、隔离、上传、路径穿越、注入、XSS、限流、日志脱敏、安全头、Docker 配置全部通过，无密钥泄露。**PASS**。

## 十二、已知缺陷

- **历史缺陷已修复**：备份恢复非原子性（P11 已解决）。
- **设计边界**：跨组件恢复为受控一致性（非分布式原子事务），SQLite/Milvus 运行态生效需重启/重建连接，已声明。

## 十三、未完成事项

- 真实 LLM / Rerank / Judge / OCR 云端能力验证——依赖有效凭据。
- 云端 Embedding 全量迁移——需凭据 + 用户授权后执行。

## 十四、发布结论

**CONDITIONAL GO**

核心产品功能、工程质量、安全、备份恢复均通过；唯一发布阻断为外部凭据无效导致真实 AI 能力未验证。该限制责任范围明确（用户/运维更换 Key）、影响明确、解除条件明确，且代码侧已具备正确识别与降级能力。凭据有效并完成真实验证后，可升级为 **GO**。凭据无效期间，**不构成完整生产就绪**。

## 十五、下一步解除阻塞所需操作

1. 登录 DashScope（阿里云百炼）控制台，确认账户正常、未欠费、已开通 `qwen-plus` 与 `gte-rerank-v2` 权限。
2. 获取有效 API Key，替换 `backend/.env` 中的 `DASHSCOPE_API_KEY`（保持 `LLM_BASE_URL` / `DASHSCOPE_BASE_URL` 不变）。
3. 重启后端容器：`docker compose up -d --no-deps --force-recreate backend`。
4. 重跑 `POST /api/models/providers/probe`（llm / rerank），确认 `state=PASS`。
5. 重跑真实 `POST /api/agent/answer`，确认真实生成、引用、Trace Token。
6. 如需云端语义检索，按 P12 方案执行 Embedding 全量迁移（备份后重建索引）。
7. 重跑评估任务，验证 Judge 指标。
8. 全部真实验证通过后，复核本报告并决定正式发布。
