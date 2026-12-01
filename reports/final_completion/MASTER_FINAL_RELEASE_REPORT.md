# MASTER — RAG Studio V2 最终发布报告（P15–P24）

日期：2026-12-01
最终分支：`release/v2-completion-p24`
审计性质：只读独立验收（未重构、未部署、未推送、未合并 main）

## 一、最终结论

**CONDITIONAL GO**

理由：核心产品功能、工程链路、本地检索/Agent/评估、安全与性能均已真实验证通过；
但所有依赖 DashScope 真实凭据的能力（LLM / 云端 Embedding / 云端 Rerank / OCR / Judge）
因凭据无效（HTTP 401）保持 BLOCKED，云端语义 Embedding 尚未迁移。
按“只有全部关键能力真实验证通过才能 GO”的标准，当前不能判定为 GO。

## 二、阶段结论

| 阶段 | 结论 | 说明 |
| --- | --- | --- |
| P15 Provider | PARTIAL | 状态机/重试/Token 完成；真实调用 401 BLOCKED |
| P16 Embedding | PARTIAL | profile 隔离与迁移工具完成；云端迁移 BLOCKED |
| P17 Judge | PARTIAL | Judge 引擎完成；真实 Judge BLOCKED |
| P18 OCR | PARTIAL | 多模态 OCR 路径完成；真实 OCR BLOCKED |
| P19 Retrieval | PASS | 隔离环境 5 策略 × 13 用例真实指标 |
| P20 Agent | PARTIAL | 证据驱动多轮 + Token Trace 完成；LLM BLOCKED |
| P21 Frontend | PARTIAL | 11 页真实 API；登录后逐页 NOT VERIFIED |
| P22 Security/Perf | PARTIAL | 安全复测通过、隔离性能真实；npm 审计 BLOCKED |
| P23 E2E | PARTIAL | 本地全链路 PASS；云端 Provider BLOCKED |
| P24 Acceptance | CONDITIONAL GO | 见本报告 |

## 三、测试结果

- 后端：`pytest` **184 passed**，`ruff` **All checks passed**。
- 前端：`lint` PASS，`vitest` 6 passed，`vite build` PASS。
- Playwright：11/11 受保护路由未登录正确重定向，0 console error；登录页截图 PASS。
- 依赖：`pip-audit` requirements.txt 无已知漏洞。
- 运行时：后端健康 200，前后端容器 healthy。

## 四、真实能力矩阵

- LLM `qwen-plus`：BLOCKED（401）
- Embedding：本地 `local_hash:v1:1024`（degraded，非语义）；云端 `text-embedding-v4` BLOCKED
- Rerank：lexical PASS；`gte-rerank-v2` BLOCKED（401）
- OCR：`qwen-vl-plus` 路径完成；真实识别 BLOCKED / NOT VERIFIED
- Judge：引擎完成；真实评分 BLOCKED

## 五、已知限制

详见 `MASTER_KNOWN_LIMITATIONS.md`。核心项：
凭据无效、云端 Embedding 未迁移、npm 审计不可用、登录后页面 E2E 未验证、
运行镜像未重建、长时 soak 未执行、日志通用脱敏 PARTIAL。

## 六、发布建议

1. 提供有效 DashScope Key（写入 `backend/.env`，不提交 Git）。
2. 在 Models 页逐 Provider 执行真实连接测试并留存证据。
3. 备份后按 P16 迁移云端 Embedding，维度保持 1024，禁止混用向量空间。
4. 重新执行 P23 真实 E2E（含 OCR/Judge/Rerank/LLM），逐项转 PASS。
5. 重建并部署前后端镜像，执行登录后 11 页 Playwright E2E 与长时稳定性测试。
6. 切换官方 npm registry 完成依赖审计。

完成以上后，可重新评估升级为 **GO**。
