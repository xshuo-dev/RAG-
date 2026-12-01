# P11 备份恢复架构审计

- 审计时间：2026-11-30
- 分支：`fix/v2-backup-atomic-restore`
- 审计文件：`backend/app/services/backup_service.py`、`backend/app/api/backup.py`、`backend/app/core/config.py`、`backend/docker-compose.yml`
- 状态：PASS

## 一、审计范围

对恢复链路全栈审计：备份创建、校验、预检查、恢复执行、回滚、并发与平台差异。

## 二、恢复原实现问题（修复前）

原 `restore_backup` 为**顺序切换、无事务、无回滚**：

- 逐组件直接调用 `_swap_file`/`_swap_dir`，任一组件失败即抛出未捕获异常，此前已切换组件不再回滚，形成 SQLite/Milvus/uploads 混合不一致状态。
- `_swap_dir` 中 `target.rename(preserved)` 在 Windows bind mount（Milvus 文件句柄锁定）下触发 `PermissionError`，直接 500，且 SQLite 已切换。
- 无并发保护，两个恢复任务可并发执行。
- 无崩溃恢复机制，进程中断后无法识别未完成事务。
- 无恢复后一致性校验，成功即返回，不验证数据真实可读。

## 三、修复后架构

恢复重写为**持久化 Journal 驱动的事务式状态机**，位于 `backup_service.py`：

- **Journal 存储**：`_backup_root()/recovery_journal/<journal_id>.json`，采用临时文件 + `os.replace` 原子写入，保证 Journal 本身不被写坏。
- **并发保护**：模块级 `_RESTORE_LOCK`（`threading.Lock`），非阻塞获取，已有恢复任务时返回 409 `restore_in_progress`。
- **组件切换**：`_swap_dir`/`_swap_file` 采用「新数据落位 staging → 旧数据重命名保留 → 落位 target」，rename 失败（跨设备/句柄锁定）时降级为 copy，返回保留/staging 路径供回滚。
- **一致性校验**：`_verify_restored` 依据备份实际内容做条件检查（SQLite integrity / Milvus 集合 / uploads），失败回滚并返回可定位错误码 `restore_verify_failed`。
- **回滚**：`_do_rollback` 按完成顺序逆序，将每个已切换组件的保留旧数据放回，清理 staging，Journal 标记 `ROLLED_BACK`。
- **崩溃恢复**：`_recover_interrupted` 检测非终态（PREPARE/VALIDATE/SNAPSHOT/QUIESCE/SWITCH/VERIFY）Journal，自动回滚到安全状态。

## 四、一致性保证边界（明确）

**多目录切换不等于真正的跨组件原子事务。** 本实现的一致性边界为：

- **单组件内**：同文件系统 rename 原子；跨设备/被锁时降级 copy，非原子但可完成。
- **跨组件**：通过 Journal + 回滚快照保证「全部切换成功，或全部回滚到切换前状态」，是**受控、可回滚的一致性保证**，而非分布式原子事务。
- **运行态生效**：受进程文件句柄限制，SQLite 最终生效以重启后端进程为前提，Milvus 以重建客户端连接（`get_milvus_client.cache_clear()`）为前提。恢复后运行态与磁盘态之间存在已知的「需重启生效」窗口，已在返回 note 中明确。

## 五、组件切换顺序

固定为 `SQLite 文件 → Milvus 目录 → uploads 目录`，每步切换后立即写 Journal，保证失败时可定位到具体组件并精确回滚已完成步骤。

## 六、审计结论

恢复架构已从无事务顺序切换升级为 Journal 事务式状态机，具备并发保护、失败回滚、崩溃恢复与一致性校验。审计 **PASS**。
