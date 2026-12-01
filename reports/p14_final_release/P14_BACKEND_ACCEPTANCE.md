# P14 后端验收

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`
- 状态：PASS

## 一、执行命令与结果

| 项 | 命令 | 结果 | 结论 |
| --- | --- | --- | --- |
| 全量测试 | `pytest -q` | **160 passed**，2 warnings（144.88s） | PASS |
| 静态检查 | `ruff check app tests` | **All checks passed!** | PASS |

> 警告为 Milvus Lite teardown 阶段日志告警，非测试失败。

## 二、API 契约与业务

- 12 个路由模块覆盖认证、知识库、文档、分块、检索、对话、Agent、评估、模型、设置、观测、备份。
- 85 条后端路由，与前端调用匹配率 100%（见 API 契约历史审计）。

## 三、数据库迁移

- 启动时 Alembic 自动升级到最新（0006_settings_backup），迁移失败为致命错误，无静默部分状态。
- SQLite `integrity_check = ok`。

## 四、Provider 配置验证

- LLM/Rerank 配置为 dashscope，模型 qwen-plus / gte-rerank-v2。
- 凭据存在但无效，真实调用 401（详见 `P14_PROVIDER_CAPABILITY_MATRIX.md`）。

## 五、错误处理与备份恢复

- Provider 错误精确分类（P12），降级透明。
- 备份恢复事务式状态机（P11），含回滚、并发保护、崩溃恢复、一致性校验。

## 六、结论

后端测试与静态检查全绿，契约、迁移、错误处理、备份恢复均验证。**PASS**。
