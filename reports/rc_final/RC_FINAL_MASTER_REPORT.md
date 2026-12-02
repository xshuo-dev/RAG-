# RAG Studio V2 RC Final 主报告

- 项目：RAG Studio V2
- 目录：`E:\RAG-Studio`
- 分支：`fix/v2-provider-no-credit-mode`
- 交付提交：`f7238bd`
- 执行时间：2026-12-02
- 最终结论：**CONDITIONAL GO**

## 1. 执行摘要

本轮完成 RC Final 的工程收尾：Observability 指标持久化、30/60/30 分钟 Soak、Docker 重启恢复、
安全与日志脱敏审计、npm 漏洞修复、RAG 核心回归、12 页前端 E2E、最终镜像构建与 Git 交付。

工程侧全部可执行任务通过；真实外部 AI 能力仍受 DeepSeek 额度不足与 DashScope Key 缺失限制，
因此不能标记为完整生产就绪，结论为 **CONDITIONAL GO**。

## 2. 环境与基线

| 项目 | 值 |
| --- | --- |
| 宿主 Python | 3.13（仅宿主） |
| 项目测试 Python | 3.12.14（`.venv`） |
| 容器 Python | 3.12.16 |
| Node.js | 24.15.0 |
| npm | 11.12.1 |
| Docker | 运行中 |
| 前端 | `http://localhost:18080/` |
| 后端 | `http://localhost:8000/` |
| 数据库 | SQLite，Alembic `0008_metric_persistence` |
| 向量库 | Milvus Lite，数据目录保留 |

## 3. RCF 任务结果

| 任务 | 状态 | 关键结果 |
| --- | --- | --- |
| RCF-01 指标持久化 | PASS | 重启后 HTTP 累计 6→16；最终计数 9483→9484 连续 |
| RCF-02 Soak | PASS | 30min 3240 请求 + 60min 6453 请求 + 30min 3228 请求，0 错误 |
| RCF-03 Docker 恢复 | PASS | users/KB/docs/chunks/probes/metrics 全部保持 |
| RCF-04 安全 | PASS（本地）/ PARTIAL（生产） | 401/403/IDOR/上传/日志/密钥隔离通过 |
| RCF-05 npm | PASS | cross-spawn 7.0.6→7.1.2，0 漏洞 |
| RCF-06 Provider | PARTIAL / BLOCKED | 配置与错误分类通过，真实生成受额度/Key 限制 |
| RCF-07 RAG 回归 | PASS（本地）/ BLOCKED（云端） | 上传→解析→索引→Hybrid→删除闭环通过 |
| RCF-08 前端 | PASS | 12 页 HTTP 200，0 API 错误，0 页面异常 |
| RCF-09 最终构建 | PASS | 后端 3/3 文件哈希一致，前端 26/26 资源一致 |
| RCF-10 Git | PASS | 33 提交领先 main，工作区干净，未推送 |

## 4. 工程质量数据

### 4.1 后端

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| pytest | `.venv\Scripts\python.exe -m pytest -q` | **219 passed**, 6 warnings, 74.16s |
| Ruff | `.venv\Scripts\python.exe -m ruff check app tests migrations` | **All checks passed** |

pytest 结束后的 milvus-lite 日志出现 `I/O operation on closed file` 的 teardown 噪音，
发生在测试汇总之后，退出码为 0，不影响测试结论。

### 4.2 前端

| 检查 | 结果 |
| --- | --- |
| ESLint | PASS |
| Vitest | 2 files / 6 tests passed |
| Vite build | PASS |
| 构建提示 | 主 chunk 约 1.07 MB（gzip 349 KB），列为性能优化项 |

### 4.3 浏览器 E2E

- 12 个业务页面全部 HTTP 200。
- `page_errors=0`，`failed_requests=0`。
- `console_errors=1`，为普通用户权限测试故意触发的 403。
- 20 张当前版本截图。
- 管理员、普通用户、匿名权限与重定向均符合预期。
- 760px 宽度下无横向溢出。

### 4.4 Soak

| 轮次 | 时长 | 请求 | 错误 | P95 | P99 |
| --- | --- | --- | --- | --- | --- |
| round1 | 30min | 3240 | 0 | 12.32ms | 16.34ms |
| round2 | 60min | 6453 | 0 | 12.87ms | 21.10ms |
| round3（最终镜像） | 30min | 3228 | 0 | 13.59ms | 22.77ms |

内存稳定，无持续增长；容器全程 healthy。单轮 2 小时未执行，标记 NOT VERIFIED。

### 4.5 Docker 恢复

| 阶段 | users | KB | docs | chunks | probes | series |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 17 | 3 | 5 | 8 | 1 | 94 |
| backend 重启 | 17 | 3 | 5 | 8 | 1 | 94 |
| frontend 重启 | 17 | 3 | 5 | 8 | 1 | 94 |
| 依次重启 | 17 | 3 | 5 | 8 | 1 | 94 |

Alembic 全程 `0008`，前端全程 HTTP 200，计数连续性验证通过。

## 5. 安全审计

| 项目 | 结果 |
| --- | --- |
| 匿名访问受保护接口 | 401 |
| 普通用户访问管理员接口 | 403 |
| 普通用户访问 metrics / audit | 403 |
| 跨用户知识库访问 | 403 |
| 篡改 JWT | 401 |
| 不支持扩展名上传 | 400，未落库 |
| 文件名清洗/大小/限流 | 通过 |
| `.env` 跟踪/镜像/历史 | 均未发现 |
| 日志脱敏（2h / 513 行） | 0 key / 0 Bearer / 0 Authorization / 0 JWT |
| 备份包敏感文件 | 未发现 `.env` |

生产加固项：TLS、非 root 容器、登录失败限流、CSP/安全响应头、服务端数据库。

## 6. Provider 真实能力

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| DeepSeek LLM | BLOCKED | 最近 Probe HTTP 402 / `provider_quota` |
| DeepSeek Token usage | NOT VERIFIED | 无成功生成响应 |
| DashScope Embedding | BLOCKED | Key 未配置 |
| DashScope Rerank | BLOCKED | Key 未配置，检索使用 lexical 降级 |
| DashScope OCR | BLOCKED | Key 未配置 |
| LLM Judge | BLOCKED | 无可用 Judge Provider |
| local_hash Embedding | DEGRADED | 本地确定性能力，不是云端语义模型 |
| lexical Rerank | PASS（降级） | 明确标记 `degraded=true` |

未使用 Mock 或本地降级结果冒充真实云端成功。

## 7. 数据与迁移

- 新迁移：`0008_metric_persistence`。
- 新增表：`metric_series`、`metric_samples`。
- 迁移为向前兼容的新增表，未修改或删除既有业务表。
- Docker volume `rag-studio-data` 保留。
- 历史备份 2 个 zip 与 1 个迁移前数据库保留。

## 8. Git 交付

- 分支：`fix/v2-provider-no-credit-mode`
- HEAD：`f7238bd`
- 领先 `origin/main`：33 个提交
- 工作区：干净
- 未推送、未合并 main、未 force push

## 9. BLOCKED 项

| 编号 | 项目 | 解除条件 |
| --- | --- | --- |
| B-01 | DeepSeek 真实生成 | 账户恢复额度 |
| B-02 | 真实 Token usage | 成功生成响应 |
| B-03~B-05 | DashScope Embedding / Rerank / OCR | 配置有效 Key |
| B-06 | LLM Judge | 配置 Judge Provider |
| B-07 | 成功 Probe 路径 | 额度/Key 恢复 |
| B-08 | 单轮 2 小时 Soak | 追加执行 |
| B-09 | 外部生产部署 | 负责人授权与生产环境 |
| B-10 | 多副本指标持久化 | 多实例改造 |
| B-11 | TLS/生产安全头 | 反向代理与容器加固 |

## 10. 发布建议

**CONDITIONAL GO**：

- 工程质量、数据恢复、安全基线、前端完整性和本地 RAG 闭环达到候选发布要求。
- 真实 LLM / Embedding / Rerank / OCR / Judge 未完成真实验证，不能标记为完整生产就绪。
- 建议在额度或 Key 恢复后，执行一次最小真实闭环（上传→解析→Embedding→检索→Rerank→LLM→引用→Judge），
  全部通过后再升级为 **GO**。
