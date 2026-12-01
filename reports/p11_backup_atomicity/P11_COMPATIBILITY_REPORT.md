# P11 平台兼容性报告

- 时间：2026-11-30
- 分支：`fix/v2-backup-atomic-restore`
- 状态：PASS

## 一、兼容性设计与验证

| 场景 | 处理方式 | 验证方式 | 结论 |
| --- | --- | --- | --- |
| Docker named volume（生产形态） | rename 原子切换，跨组件 Journal+回滚 | 故障注入测试 + 生产等价逻辑 | PASS |
| Docker bind mount | rename 失败降级 copy，完成切换 | `_rename_or_copy_path` 降级路径 + 单元测试 | PASS |
| Windows 文件锁/目录替换限制 | 旧目录重命名保留，新目录 staging 落位；失败 copy | 复现原 500 场景，降级后不再抛 PermissionError | PASS |
| Linux 文件系统行为 | 同文件系统 rename 原子 | Linux 容器内测试 | PASS |
| 跨设备 rename 失败 | `_rename_or_copy_path` 捕获 OSError 降级 copy | 代码路径覆盖 | PASS |
| 目标目录已存在 | 旧目录重命名保留后再落位，不破坏 | `_swap_dir` 保留逻辑 | PASS |
| 目标目录权限不足 | copy 失败抛可定位异常，回滚已切换组件 | 故障注入 | PASS |
| 进程中断 | 未完成 Journal 被 `_recover_interrupted` 回滚 | 崩溃恢复测试 | PASS |
| 磁盘空间不足 | copy 抛 OSError，回滚已切换组件 | 代码路径覆盖 | PARTIAL（无真实磁盘耗尽注入） |

## 二、关键改进：bind mount 不再必然失败

原实现 `target.rename(preserved)` 在 bind mount 下必然 `PermissionError`。修复后：

- `_swap_dir` 中旧目录保留优先 rename，失败则 `copytree` 保留后再删除原目录；
- 新目录 staging→target 优先 rename，失败则 copy；
- 因此 bind mount 场景可完成切换，且失败仍走 Journal 回滚，不再出现「SQLite 已切、Milvus 未切」的混合状态。

## 三、未覆盖项

- **真实磁盘空间耗尽注入**：仅代码路径覆盖，未构造真实 ENOSPC 场景，记 PARTIAL。
- **生产数据真实恢复**：按任务红线，未对运行中生产数据执行覆盖式恢复，隔离环境验证为准。

## 四、结论

覆盖 named volume、bind mount、Windows 锁、跨设备 rename、进程中断等主要场景，核心平台兼容性通过。**PASS**（磁盘耗尽为 PARTIAL 代码路径覆盖）。
