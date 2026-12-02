# RC Final 任务矩阵

- 项目：RAG Studio V2
- 分支：`fix/v2-provider-no-credit-mode`
- 执行时间：2026-12-02
- 状态口径：PASS / FAIL / PARTIAL / BLOCKED / NOT VERIFIED

## 1. 总览

| 任务 | 内容 | 状态 | 证据 |
| --- | --- | --- | --- |
| RCF-01 | Observability 指标持久化 | PASS | `OBSERVABILITY_PERSISTENCE_REPORT.md` |
| RCF-02 | Soak Test（30 + 60 + 最终镜像 30 分钟） | PASS | `SOAK_TEST_REPORT.md` |
| RCF-03 | Docker 重启与数据恢复 | PASS | `DOCKER_RECOVERY_REPORT.md` |
| RCF-04 | 安全审计 | PASS（本地）/ PARTIAL（生产加固） | `SECURITY_AUDIT_REPORT.md` |
| RCF-05 | npm 依赖安全审计 | PASS | `NPM_AUDIT_REPORT.md` |
| RCF-06 | 真实 Provider 验证准备 | PARTIAL / BLOCKED | `PROVIDER_READINESS_REPORT.md` |
| RCF-07 | RAG 核心功能回归 | PASS（本地）/ BLOCKED（云端） | `RAG_REGRESSION_REPORT.md` |
| RCF-08 | 前端与 API 全量验收 | PASS | `FRONTEND_E2E_REPORT.md` |
| RCF-09 | Docker 最终候选构建 | PASS | 本文件第 3 节 |
| RCF-10 | 最终 Git 交付 | PASS | `GIT_DELIVERY_REPORT.md` |

## 2. 分项状态

### RCF-01 Observability 持久化

| 子项 | 状态 |
| --- | --- |
| `metric_series` / `metric_samples` 表与迁移 | PASS |
| 15s 增量落盘、5min 采样、7 天保留 | PASS |
| 重启恢复累计值 | PASS |
| 查询 API 与过滤 | PASS |
| Probe 不计入生成统计 | PASS |
| Token/Cost UNKNOWN 语义 | PASS |
| 前端持久化面板 | PASS |
| 多实例扩展 | NOT VERIFIED |

### RCF-02 Soak Test

| 轮次 | 计划 | 实际 | 请求 | 错误 | P95 | P99 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| smoke | 12s | 12s | 19 | 0 | 725.24ms（冷启动） | — | PASS |
| round1 | 30min | 1800s | 3240 | 0 | 12.32ms | 16.34ms | PASS |
| round2 | 60min | 3601s | 6453 | 0 | 12.87ms | 21.10ms | PASS |
| round3（最终镜像） | 30min | 1800s | 3228 | 0 | 13.59ms | 22.77ms | PASS |

2 小时轮次未执行，标记 NOT VERIFIED。

### RCF-03 Docker 恢复

| 子项 | 状态 |
| --- | --- |
| backend 单独重启 | PASS |
| frontend 单独重启 | PASS |
| 依次重启 | PASS |
| users / KB / documents / chunks 保持 | PASS |
| Probe / Metric 保持 | PASS |
| 计数连续（9483→9484） | PASS |
| Alembic 0008 保持 | PASS |
| 多副本恢复 | NOT VERIFIED |

### RCF-04 安全

| 子项 | 状态 |
| --- | --- |
| 匿名/普通用户/管理员权限边界 | PASS |
| 越权与 IDOR | PASS |
| JWT 篡改 | PASS |
| 上传扩展名/大小/限流/文件名清洗 | PASS |
| `.env` 未跟踪、未入镜像 | PASS |
| 历史提交密钥扫描 | PASS |
| 日志脱敏扫描（2h / 513 行，0 命中） | PASS |
| 生产 TLS、非 root、安全头 | PARTIAL |

### RCF-05 npm

| 子项 | 状态 |
| --- | --- |
| 官方 registry audit | PASS |
| cross-spawn critical 修复 | PASS（7.0.6 → 7.1.2） |
| 修复后 0 漏洞 | PASS |
| ESLint / Vitest / Build | PASS |

### RCF-06 Provider

| 子项 | 状态 |
| --- | --- |
| DeepSeek 配置与 Base URL | PASS |
| 模型名独立配置 | PASS |
| 402 额度不足分类 | PASS |
| 401/429/5xx 分类 | PASS（单元/集成测试） |
| Agent Provider HTTP 错误归类 BLOCKED | PASS（本轮修复） |
| Rerank 熔断与降级 | PASS |
| DeepSeek 真实生成 | BLOCKED（额度不足） |
| DashScope Embedding/Rerank/OCR | BLOCKED（无 Key） |
| Judge | BLOCKED |
| 真实 Token usage | NOT VERIFIED |

### RCF-07 RAG 回归

| 子项 | 状态 |
| --- | --- |
| 上传/解析/分块/索引/删除 | PASS |
| Dense / Sparse / Hybrid / RRF | PASS |
| 多样性裁剪与来源 | PASS |
| lexical Rerank 降级 | PASS |
| 真实 Rerank | BLOCKED |
| 引用溯源 | PASS |
| 多轮会话持久化 | PASS |
| 普通 Chat 真实 LLM 回答 | BLOCKED |
| Agent 本地 extractive 回答 | PASS |
| Evaluation 本地确定性指标 | PASS |
| Evaluation LLM Judge | BLOCKED |

### RCF-08 前端

| 子项 | 状态 |
| --- | --- |
| 12 个页面 HTTP 200 | PASS |
| 关键内容渲染 | PASS |
| API 错误 0 | PASS |
| Page error 0 / Failed request 0 | PASS |
| Console 错误 1（预期 403） | PASS |
| 管理员/普通用户/匿名权限 | PASS |
| 响应式无横向溢出 | PASS |
| 20 张当前版本截图 | PASS |

## 3. RCF-09 最终候选构建

| 子项 | 结果 |
| --- | --- |
| backend 镜像构建 | PASS |
| frontend 镜像构建 | PASS |
| backend 关键文件哈希与工作区一致 | PASS（3/3） |
| frontend 静态资源与本地 dist 一致 | PASS（26/26） |
| 容器健康 | PASS |
| Alembic 版本 | PASS（`0008_metric_persistence`） |
| 登录与核心 API | PASS |
| Volume 保留 | PASS |

## 4. RCF-10 Git 交付

| 子项 | 状态 |
| --- | --- |
| 当前分支正确 | PASS |
| 提交链完整 | PASS |
| `.env` / 密钥未提交 | PASS |
| 工作区干净 | 待最终提交确认 |
| 未推送 / 未合并 main | PASS |

## 5. 结论

- 工程质量：达到候选发布要求。
- 真实外部 AI 能力：受额度与 Key 限制，BLOCKED / NOT VERIFIED。
- 综合建议：**CONDITIONAL GO**，不作为完整生产就绪。
