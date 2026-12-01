# P11 故障注入测试结果

- 时间：2026-11-30
- 分支：`fix/v2-backup-atomic-restore`
- 测试文件：`backend/tests/test_restore_atomicity.py`
- 环境：隔离 tmp_path 目录 + 独立 SQLite/Milvus/uploads，未触碰真实业务数据
- 状态：PASS

## 一、执行命令与结果

```
python -m pytest tests/test_restore_atomicity.py -q
5 passed in 7.27s
```

## 二、故障注入覆盖

| 注入场景 | 测试 | 注入方式 | 预期 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- |
| uploads 切换失败 | `test_restore_rollback_when_uploads_swap_fails` | monkeypatch `_swap_dir` 对 uploads 抛 OSError | 500，已切换组件回滚，旧数据完整 | 500 `restore_failed`，uploads 回到切换前 | PASS |
| 一致性校验失败 | `test_restore_rollback_when_verify_fails` | monkeypatch `_verify_restored` 返回错误 | 500 `restore_verify_failed`，回滚 | 500 `restore_verify_failed`，旧数据完整 | PASS |
| 并发恢复请求 | `test_restore_concurrent_guard` | 持锁调用恢复接口 | 409 `restore_in_progress` | 409 `restore_in_progress` | PASS |
| 进程中途退出（崩溃恢复） | `test_crash_recovery_rolls_back_incomplete_journal` | 构造 SWITCH 阶段未完成 Journal | 自动回滚，Journal 标记 ROLLED_BACK | 回滚成功，旧数据放回 | PASS |
| 正常恢复事务 | `test_normal_restore_is_atomic_and_commits` | 无注入，正常恢复 | 200 PASS，Journal COMMITTED，回滚备份生成 | 全部满足 | PASS |

## 三、故障注入未覆盖项（记录）

- **SQLite 切换失败独立注入**：当前以「校验失败 + uploads 切换失败」覆盖回滚路径，SQLite 切换失败走同一回滚机制，未单独注入（回滚逻辑一致）。
- **Journal 写入失败注入**：Journal 采用原子写，写入失败会直接在 PREPARE 阶段终止、无副作用，未构造真实磁盘故障。
- **回滚本身失败注入**：回滚对 OSError 做了容错（记录不中断），未构造回滚二次失败。
- **恢复过程中服务异常重启**：以「未完成 Journal 崩溃恢复」等价覆盖。

以上未覆盖项均为代码路径分析，非真实注入，记 **PARTIAL**，但不阻断核心回滚与恢复验证。

## 四、结论

核心故障注入（切换失败回滚、校验失败回滚、并发保护、崩溃恢复、正常事务提交）全部通过，旧数据完整性在失败路径下得到验证。**PASS**（部分次要场景为代码路径覆盖）。
