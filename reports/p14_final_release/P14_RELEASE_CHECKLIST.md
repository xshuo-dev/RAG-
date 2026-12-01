# P14 发布清单

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`

## 一、发布前必检项

| # | 检查项 | 状态 | 证据 |
| --- | --- | --- | --- |
| 1 | 后端全量测试 | PASS | `160 passed`（`P14_BACKEND_ACCEPTANCE.md`） |
| 2 | Ruff 静态检查 | PASS | `All checks passed!` |
| 3 | 前端 ESLint | PASS | `exit=0` |
| 4 | 前端 Vitest | PASS | `6 passed` |
| 5 | 前端 Vite 构建 | PASS | `built in 1.34s` |
| 6 | Playwright 全页面 | PASS | 11 页 0 错误 |
| 7 | Docker 服务健康 | PASS | 双服务 healthy |
| 8 | SQLite 完整性 | PASS | `integrity_check = ok` |
| 9 | Milvus 集合 | PASS | 4 集合存在 |
| 10 | 备份恢复可靠性 | PASS | P11 事务式状态机，故障注入通过 |
| 11 | 安全审计 | PASS | 见 `P14_SECURITY_AUDIT.md` |
| 12 | Git 提交链 | PASS | P11–P13 独立提交，工作区干净 |
| 13 | 敏感信息 | PASS | 无密钥入版本库 |

## 二、发布阻断项（必须解除）

| # | 阻断项 | 状态 | 解除操作 |
| --- | --- | --- | --- |
| 1 | DashScope 凭据无效 | **BLOCKED** | 更换有效 `DASHSCOPE_API_KEY`，重启后端，重跑 `probe` 与真实 E2E |

凭据有效前，真实 LLM/Rerank/Judge 能力未验证，**不具备完整生产发布条件**。

## 三、发布决策标准

- **GO**：所有阻断项通过，真实 AI 能力达产品声明。
- **CONDITIONAL GO**：核心功能通过，存在明确、可解除的非关键限制。
- **NO-GO**：存在数据安全、恢复可靠性、核心业务或严重安全漏洞。

## 四、发布前确认

- [x] 核心产品功能完整（11 页面、全业务闭环）
- [x] 代码测试通过（后端 160、前端 6、构建/lint 全绿）
- [x] 安全审计通过
- [x] 备份恢复可靠（P11 已修复并验证）
- [ ] 真实 LLM 调用验证（**待凭据**）
- [ ] 真实 Rerank 调用验证（**待凭据**）
- [ ] Judge 指标真实验证（**待凭据**）

## 五、结论

核心工程与安全达标；唯一发布阻断为外部凭据，解除后即可从 CONDITIONAL GO 升级为 GO。
