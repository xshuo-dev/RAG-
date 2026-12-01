# P11 恢复状态机

- 时间：2026-11-30
- 分支：`fix/v2-backup-atomic-restore`
- 状态：PASS

## 一、状态机总览

恢复以持久化 Journal 记录状态与进度，每个阶段有明确成功/失败判据：

```
PREPARE → VALIDATE → SNAPSHOT → QUIESCE → SWITCH → VERIFY → COMMIT → COMMITTED
              │           │         │        │        │
              └───────────┴─────────┴────────┴────────┘（任一失败 → ROLLBACK → ROLLED_BACK）
```

## 二、各阶段定义与判据

| 阶段 | 职责 | 成功判据 | 失败处理 |
| --- | --- | --- | --- |
| PREPARE | 创建 Journal，写入初始状态 | Journal 成功落盘 | 直接终止，无副作用 |
| VALIDATE | 校验备份完整性（文件存在 + SHA256） | `verify_backup` 通过 | 终止，不切换 |
| SNAPSHOT | 创建当前状态回滚备份 | 回滚备份创建成功并记录 id | 终止，无副作用 |
| QUIESCE | 阻止恢复期间冲突写入 | 进程内 `_RESTORE_LOCK` 持有 | 已在锁外拒绝（409） |
| SWITCH | 逐组件切换 SQLite→Milvus→uploads | 每组件切换并写 Journal | 抛异常 → ROLLBACK |
| VERIFY | 一致性校验（SQLite/Milvus/uploads） | 校验无错误 | 抛 `restore_verify_failed` → ROLLBACK |
| COMMIT | 更新备份记录为 restored | 记录落库 | 异常 → ROLLBACK |
| COMMITTED | 终态，恢复成功 | — | — |
| ROLLBACK | 逆序回滚已切换组件，清理 staging | 各组件保留旧数据放回 | 记录，尽量完成 |
| ROLLED_BACK | 回滚终态 | — | — |
| RECOVERY | 进程重启后检测未完成 Journal | 未完成 Journal 被回滚 | 记录并回滚 |

## 三、Journal 结构

```json
{
  "journal_id": "restore-20261130...-pid",
  "backup_id": 2,
  "phase": "SWITCH",
  "completed_swaps": [
    {"kind": "file", "target": ".../app.db", "staging": "...", "preserved": "...app.db.pre-restore-..."},
    {"kind": "dir", "target": ".../milvus.db", "staging": "...", "preserved": "...milvus.db.pre-restore-..."}
  ],
  "replaced": ["sqlite/app.db", "milvus/", "uploads/"],
  "rollback_backup_id": 3,
  "error": null,
  "created_at": "...",
  "updated_at": "..."
}
```

每个 completed_swap 记录 `target/staging/preserved`，是回滚的依据。每步切换后立即写 Journal，保证崩溃后可精确定位并回滚。

## 四、生命周期管理

- **临时目录（staging）**：切换成功后由 rename 消费为 target；回滚时清理。
- **旧目录（preserved）**：切换时保留，回滚时放回 target，验证成功（COMMITTED）后由系统在下次备份/清理时自然回收，不在恢复事务内删除，避免成功恢复后无法回退。
- **失败目录**：回滚时以 `.rollback-trash-*` 命名移出，避免覆盖新数据。

## 五、一致性边界重申

跨组件非分布式原子事务，靠 Journal+回滚实现「全切或全回」；SQLite/Milvus 受进程句柄限制，运行态生效需重启/重建连接，为已知边界。

## 六、结论

状态机覆盖任务书要求的全部 9 个环节，每步有明确判据与失败处理，支持重复调用与安全恢复。**PASS**。
