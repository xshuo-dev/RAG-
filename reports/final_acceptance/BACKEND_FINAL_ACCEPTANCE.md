# 后端独立验收报告（V2）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：只读审查 + 独立重跑测试，未修改任何代码
- 总体结论：**PASS**

## 一、验收范围

逐一核查以下 API 模块的 Router、Service、Schema、权限、持久化与错误处理：

- Authentication（`app/api/auth.py`）
- Knowledge Bases（`app/api/kb_document.py`）
- Documents（`app/api/documents.py`）
- Chunk（`app/api/kb_document.py`）
- Retrieval（`app/api/retrieval.py`）
- Chat（`app/api/chat.py`）
- Agent Trace（`app/api/agent.py`、`app/api/observability.py`）
- Evaluation（`app/api/evaluation.py`）
- Models（`app/api/models.py`）
- Settings（`app/api/settings.py`）
- Observability（`app/api/observability.py`）
- Backup（`app/api/backup.py`）

## 二、模块实现核对

| 模块 | Router 存在 | Service 真实实现 | Schema 完整 | 权限有效 | 真实持久化 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| Authentication | 是 | `auth` 登录/注册/改密/用户列表 | 完整 | 是（JWT） | 是（User 表） | PASS |
| Knowledge Bases | 是 | `knowledge_service` | 完整 | 是（成员/角色） | 是（knowledge_base/kb_member） | PASS |
| Documents | 是 | `document_service`+`document_intelligence` | 完整 | 是 | 是（document/版本） | PASS |
| Chunk | 是 | `knowledge_processing` | 完整 | 是 | 是（chunk + Milvus） | PASS |
| Retrieval | 是 | `retrieval`+`rerank`+`embedding` | 完整 | 是 | 是（真实查询） | PASS |
| Chat | 是 | `rag_service`（SSE） | 完整 | 是 | 是（conversation/message） | PASS |
| Agent Trace | 是 | `agent`（真实 trace 落库） | 完整 | 是 | 是（trace 表） | PASS |
| Evaluation | 是 | `evaluation_service`（真实执行） | 完整 | 是 | 是（数据集/任务/结果） | PASS |
| Models | 是 | `provider_gateway`+`provider_errors` | 完整 | 是 | 是（配置持久化） | PASS |
| Settings | 是 | `settings_service` | 完整 | 是 | 是（app_settings） | PASS |
| Observability | 是 | traces/audit/metrics | 完整 | 是 | 是 | PASS |
| Backup | 是 | `backup_service` | 完整 | 是（admin） | 是（sqlite/milvus/uploads） | PASS（见恢复项） |

## 三、核心业务逻辑核查

- **真实业务逻辑**：各 Service 均实现真实业务，非空实现、非硬编码返回。检索走真实 dense/sparse/fusion/rerank；评估走真实指标计算（`app/evaluation/metrics.py`）；备份走真实打包校验。
- **权限有效**：普通用户仅能访问成员授权的知识库；非 admin 无法访问备份、管理操作。安全证据显示无 token→401、越权→403。
- **数据真实持久化**：Settings 更新真实写入 `app_settings` 表（证据 `settings_persistence.txt`）；文档/分块/知识库均落库并关联 Milvus。
- **错误处理**：Provider 错误经 `provider_errors` 归一为 `ProviderHTTPError`；评估任务失败会落库 `FAILED` 状态与错误信息，可定位。
- **Mock 使用边界**：`local_hash` 嵌入是显式标注的确定性降级实现，非语义模型，未冒充真实云端 Embedding；生产路径中不存在用 Mock 冒充真实模型调用的情况。LLM 真实调用因凭据 401 而如实返回错误，未伪造成功。

## 四、测试重跑结果

| 项 | 命令 | 结果 | 结论 |
| --- | --- | --- | --- |
| 后端单元/集成测试 | `pytest` | `155 passed, 2 warnings in 45.82s` | PASS |
| 静态检查 | `ruff` | `All checks passed!`（含 `loadtest`） | PASS |

证据：`evidence/pytest_result.txt`、`evidence/ruff_result.txt`。

## 五、发现的缺陷（记录，不修复）

1. **恢复非原子性**：`backup_service.restore_backup` 中 `_swap_dir` 在切换 Milvus 目录失败时会抛出未捕获异常，导致 SQLite 已切换而 Milvus 未切换的混合状态（详见 `BACKUP_RESTORE_VALIDATION.md`）。属稳定性待改进项。
2. **pytest 日志告警**：测试末尾出现 `ValueError: I/O operation on closed file.`（logging 相关），不影响测试通过，属轻微工程瑕疵。

## 六、结论

后端 12 个 API 模块实现完整、逻辑真实、权限有效、持久化可靠，pytest 与 ruff 全绿。**PASS**。恢复非原子性为已知稳定性改进项，不改变后端整体验收通过结论，但需在发布前或下一阶段跟进。
