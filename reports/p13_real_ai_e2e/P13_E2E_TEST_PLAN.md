# P13 真实 AI 端到端测试计划

- 时间：2026-12-01
- 分支：`feat/v2-real-ai-e2e`
- 状态：PASS（计划已执行）

## 一、测试目标

验证从文档上传到知识检索、模型生成、引用、Agent Trace、评估的**真实业务链路**，而非仅接口或 Mock。区分真实调用、集成测试、模拟与 Mock。

## 二、隔离环境

- 独立后端容器 `rag-p13-backend`，独立命名卷 `rag-p13-e2e`（SQLite / Milvus / uploads / backups 全部隔离）。
- 独立测试知识库 `P13-E2E-KB`，独立测试文档，独立 Trace 数据。
- **未触碰生产知识库与生产数据**，测试后容器与卷已清理，生产容器保持完好。

## 三、测试链路（17 步）

| # | 步骤 | 验证方式 |
| --- | --- | --- |
| 1 | 用户登录 | admin 真实登录取 token |
| 2 | 创建知识库 | POST 创建，校验 id |
| 3 | 上传 TXT/MD/PDF/DOCX | 真实上传 4 个文件 |
| 4 | 文档解析 | 检查 parser / status |
| 5 | Chunk 切分 | 检查 chunk 数量与内容 |
| 6 | Embedding 生成 | 真实 embedding（local_hash 降级） |
| 7 | 向量入库 | Milvus 索引状态 |
| 8 | Dense / Sparse / Hybrid 检索 | 三种 mode 真实检索 |
| 9 | RRF / 加权融合 | hybrid trace 融合计数 |
| 10 | Rerank | 真实 rerank（降级 lexical） |
| 11 | Agent Planner | 真实规划步骤 |
| 12 | Retrieval Agent | 真实检索工具调用 |
| 13 | LLM 生成 | 真实 LLM 调用（凭据 BLOCKED 如实呈现） |
| 14 | 答案引用 | citations 结构 |
| 15 | Agent Trace | 真实 span 落库 |
| 16 | Evaluation | 真实评估任务与本地指标 |
| 17 | 删除测试知识库及资源 | 清理验证 |

## 四、测试文档

- `policy.txt`（退货/发票/配送）、`after_sales.md`（退换货流程）、`membership.docx`（会员权益）、`payment.pdf`（支付退款规则）。

## 五、真实性声明

- 真实 Provider：LLM/Rerank 为 dashscope（凭据无效，401 如实记录为 BLOCKED）；Embedding 为 local_hash（确定性降级，明确标注非语义模型）。
- 无 Mock 冒充真实调用；无伪造回答、Token、延迟。

## 六、执行结果

各步骤实际证据见 `P13_DOCUMENT_PIPELINE_RESULTS.md`、`P13_RETRIEVAL_QUALITY_RESULTS.md`、`P13_REAL_PROVIDER_RESULTS.md`、`P13_AGENT_TRACE_RESULTS.md`、`P13_FRONTEND_E2E_RESULTS.md`。
