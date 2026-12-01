# MASTER — 遗留任务清零清单（P15–P24）

项目：RAG Studio V2
基线：`feb8565`（P14 完成），开发分支 `feat/v2-completion-p15-provider`
生成时间：2026-12-01

分类口径：CODE_MISSING（功能缺失需实现）、CODE_DEFECT（代码缺陷需修复）、
CONFIG_BLOCKED（缺配置）、EXTERNAL_BLOCKED（缺外部凭据/依赖）、
NOT_VERIFIED（未验证）、DOCUMENTATION（文档）、COMPLETE（已完成）。

## P15 — Provider 诊断与验证体系
- [x] 统一 Provider 状态机（latency/error/degraded/last_verified） — CODE_DEFECT → COMPLETE
- [x] LLM 重试 + Token 统计（LLMCallStats） — CODE_MISSING → COMPLETE
- [x] Rerank 真实探测验证 — CODE_MISSING → COMPLETE
- [x] probe_provider 返回真实状态（修复恒 PASS 缺陷） — CODE_DEFECT → COMPLETE
- [x] user_message 返回类型一致性修复 — CODE_DEFECT → COMPLETE
- [ ] 真实 LLM/Rerank 调用验证 — EXTERNAL_BLOCKED（DASHSCOPE_API_KEY 无效 401）

## P16 — Embedding 向量版本与迁移
- [x] Embedding 抽象与向量版本/profile 隔离（local_hash:v1:1024 vs dashscope:text-embedding-v4:1024） — COMPLETE（`a650c27`）
- [x] 完整迁移工具（备份→新索引→重嵌入→批量写入→校验→切换→回滚） — COMPLETE（`a650c27`）
- [ ] 真实 Embedding 调用验证 — EXTERNAL_BLOCKED（凭据无效）
- 约束：不得改变现有 Milvus 集合维度，不得清除生产数据。

## P17 — LLM Judge 评估引擎
- [x] 真实 LLM Judge 引擎（faithfulness / relevancy / context-precision / context-recall / citation-accuracy / hallucination） — COMPLETE（`93f913d`）
- [x] Judge 提示词版本、输入/输出日志、延迟/Token、重试与追踪 — COMPLETE（`93f913d`）
- [x] 确定性指标与 Judge 指标严格区分 — COMPLETE（`93f913d`）
- [ ] 真实 Judge 调用验证 — EXTERNAL_BLOCKED（凭据无效）

## P18 — OCR 文档识别
- [x] OCR Provider 实现（DashScope 多模态识别路径） — COMPLETE（`6751d62`）
- [x] 文本提取、页面/坐标、重试、质量检查、分块管道集成 — COMPLETE（`6751d62`）
- [ ] 真实扫描 PDF + 图片识别验证 — EXTERNAL_BLOCKED / NOT_VERIFIED
- 现状：容器内无 pytesseract/PIL/fitz/pdf2image/easyocr/rapidocr，无 tesseract 二进制。

## P19 — 检索基准与对比
- [x] 标准检索数据集（简单/多条件/跨文档/长文本/同义词/歧义/无答案/多跳） — COMPLETE（13 用例/8 类）
- [x] 对比 dense / bm25 / hybrid / RRF / weighted / rerank — COMPLETE（5 策略）
- [x] 输出各策略确定性指标对照 — COMPLETE（隔离环境真实检索）
- [ ] 真实云端 Embedding/Rerank 对比 — EXTERNAL_BLOCKED（凭据无效，rerank 降级 lexical）
- 约束：不修改 ground truth。

## P20 — Agentic RAG 增强与验证
- [x] 多轮检索、证据驱动下一步、证据不足拒绝、引用校验器、工具注册表、循环护栏、超时/工具失败处理 — COMPLETE（`evidence_gap_refine`）
- [x] 真实 Token 统计接入 Agent Trace — COMPLETE（`trace["llm"]`）
- [x] 无虚构 span/token/延迟 — 单测验证（真实调用仍 BLOCKED）
- 现状：agent/ 已有 planner/orchestrator/answer/evidence/tools/graph_tool。

## P21 — 前端 11 页面完善
- [x] 11 业务页面真实 API 数据、状态、表单、权限、分页/搜索/筛选/刷新/响应式 — COMPLETE（构建/单测级）
- [x] Models 页（provider/model/默认/embedding/rerank/judge/ocr/probe/降级） — COMPLETE
- [x] Observability 页（请求/Token/延迟/成本/错误/缓存/provider） — COMPLETE（成本如实标注未接入）
- [ ] 浏览器实机逐页验收 — NOT VERIFIED（P23 E2E 覆盖）
- [x] 不伪造指标 — COMPLETE（真实计数器聚合）

## P22 — 生产安全与性能
- [x] 安全：JWT/RBAC/CORS/限流/上传/MIME/路径穿越/SQLi/XSS/CSRF/SSRF/密钥/Docker/依赖 — PASS（日志脱敏 PARTIAL）
- [x] 性能：批量嵌入、混合检索、重排、并发（隔离环境） — PASS（真实测量）
- [ ] npm 依赖审计 — BLOCKED（镜像未实现安全端点）
- [ ] 真实模型性能 — BLOCKED（凭据无效）
- 约束：仅隔离数据。

## P23 — 独立端到端验证
- [x] 独立 E2E 环境全链路（上传→解析→分块→嵌入→索引→混合检索→重排→Agent→引用→Trace→确定性评估） — PASS（`test_p23_e2e.py`）
- [x] 逐 Provider 记录模型/维度/状态 — PASS（真实调用仍 BLOCKED）
- [ ] 真实 LLM/Rerank/OCR/Judge 与云端 Embedding — BLOCKED（凭据 401）
- 约束：任一未成功即单独 BLOCKED/NOT VERIFIED，不冒充。

## P24 — 最终独立验收
- [x] 后端 pytest + ruff；前端 lint + vitest + build + Playwright 路由 — PASS（184 passed / 6 tests / 11 routes）
- [x] Docker 健康 + 运行时健康 + 安全响应头 + 密钥扫描 — PASS
- [ ] 登录后 11 页逐页 E2E、长时 soak、重启持久化 — NOT VERIFIED
- [ ] AI 能力真实矩阵（LLM/Embedding/Rerank/OCR/Judge） — BLOCKED（凭据 401）
- [x] 最终裁定 — **CONDITIONAL GO**（见 `MASTER_FINAL_RELEASE_REPORT.md`）

## 全局 EXTERNAL_BLOCKED（核心）
- DASHSCOPE_API_KEY 当前无效，所有真实 DashScope 调用（LLM/Embedding/Rerank/OCR/Judge）
  返回 HTTP 401 invalid_api_key。不得用 Mock 冒充、不得伪造 PASS。
- 需用户在 DashScope 控制台提供有效凭据后，P15/P16/P17/P18/P23 的真实验证方可转 PASS。

## 执行顺序
P15(完成) → P16 → P17 → P18 → P19 → P20 → P21 → P22 → P23 → P24
每阶段独立分支、独立提交、保留回滚点，不推送、不合并 main。
