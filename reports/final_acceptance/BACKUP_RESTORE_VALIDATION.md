# Backup / Restore 专项验收报告（V4-F）

- 验收时间：2026-11-30
- 验收分支：`feat/v2-full-product-repair`，HEAD `42ac72db`
- 验收方式：隔离容器 + 隔离数据，未对生产运行数据执行任何覆盖式恢复
- 证据：`evidence/flow_F_backup.txt`、`evidence/isolated_restore/*`、`evidence/restore_traceback.txt`

## 一、验收安全前提

- 生产实例 `rag-studio-backend`（named volume `rag-studio-data`）**未执行任何覆盖式恢复**，数据完好。
- 所有恢复验证在隔离容器中进行，使用独立数据卷/目录。
- 未执行 `docker compose down -v`，未删除数据库卷、历史备份、上传文件。

## 二、备份创建与完整性（隔离环境）

- `F-create: id=2 name=VA-BK-20261130202932 status=created present=True size=1446206`，备份真实创建。
- `F-verify: status=PASS files=6 components=sqlite,milvus,uploads,config_template`，校验通过，含 SQLite、Milvus、上传文件、配置模板四类组件。
- **排除敏感信息**：`F-excluded: .env / API Key / JWT Secret`，备份包不含 `.env` 与任何密钥。
- **预检查**：`F-precheck: status=PASS blocked=False`，恢复前检查可用。

备份创建、校验、内容、组件完整性均通过，不含密钥。**PASS**。

## 三、恢复验证 — 两种存储形态

### 隔离容器 2（named volume，与生产一致）— PASS

使用 named volume `rag-acc-iso-data`（与生产存储形态一致）：

- P1：创建 KB（id=2）、上传文档、创建基线备份（id=1），基线计数 `kb 2 / docs 1 / chunks 1`。
- P2：新增额外 KB（id=3），制造与基线的差异。
- P3：校验 `PASS`；恢复 `status=PASS`，`replaced=sqlite/app.db-shm,sqlite/app.db,sqlite/app.db-wal,milvus/,uploads/`，自动创建回滚备份 `rollback=2`。
- 恢复后磁盘 SQLite `integrity ok`，KB 数回到基线（`['Default Knowledge Base', 'ISO2-KB']`，ISO2-EXTRA 移除）。
- **重启容器后** API 正确反映恢复结果：仅 `ISO2-KB + Default Knowledge Base`，ISO2-EXTRA 消失。

生产存储形态下，备份校验、恢复、回滚备份、重启后数据一致性均验证通过。**PASS**。

### 隔离容器 1（Windows bind-mount）— FAIL（环境 + 缺陷）

使用 Windows bind-mount `/app/data`：

- 恢复调用返回 **HTTP 500**，异常为 `PermissionError: [Errno 13]`，发生在 `backup_service.py` 第 389 行 `_swap_dir` 的 `target.rename(preserved)`（对 Milvus 目录重命名）。
- **恢复非原子**：SQLite 已在磁盘切换，Milvus 切换失败，运行态 API 显示陈旧数据 → 出现磁盘与运行态不一致的混合状态。
- 证据：`evidence/restore_traceback.txt`、`evidence/isolated_restore/restore_findings.txt`。

该 500 由 Windows bind-mount 的文件锁限制触发，但**恢复非原子 + 未捕获异常导致混合状态**是真实稳定性缺陷，非纯环境问题。

## 四、恢复后数据对比

| 项 | named volume（生产形态） | bind-mount |
| --- | --- | --- |
| 恢复返回 | PASS | HTTP 500 |
| 替换组件 | sqlite/*, milvus/, uploads/ | SQLite 已换、Milvus 未换 |
| 回滚备份 | 自动创建（id=2） | 已创建 1 个 |
| 磁盘一致性 | integrity ok，KB 回到基线 | 混合不一致 |
| 重启后 API | 正确反映基线 | 未完成 |

## 五、缺陷记录（不修复）

1. **恢复非原子性**：`backup_service.restore_backup` 中 `_swap_dir` 在 Milvus 目录切换失败时抛出未捕获异常，SQLite 已切换而 Milvus 未切换，形成混合状态。建议下一阶段将多目录切换改为先备份到临时目录、全部就绪后统一替换，并对失败做回滚与明确错误提示。
2. **Windows bind-mount 不兼容**：bind-mount 下目录 rename 受文件锁限制，恢复必然失败。生产为 named volume，不受影响，但如需支持 bind-mount 需调整实现。

## 六、结论

- 备份创建、校验、内容、密钥排除：**PASS**。
- 生产存储形态（named volume）下恢复、回滚、重启一致性：**PASS**。
- 恢复非原子性与 bind-mount 500：真实缺陷，**记录不修复**。

整体 **PARTIAL**。备份可安全恢复（在生产存储形态下验证通过），但恢复存在非原子稳定性缺陷，建议发布前或下一阶段跟进修复。
