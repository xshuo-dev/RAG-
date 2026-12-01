# Backup/Restore 隔离验证摘要

## 环境
- 生产运行实例：rag-studio-backend (named volume rag-studio-data)，未执行任何覆盖式恢复。
- 隔离容器 1 (rag-acc-isolated)：Windows bind-mount /app/data，端口 8001。
- 隔离容器 2 (rag-acc-iso2)：named volume rag-acc-iso-data（与生产一致），端口 8002。

## 隔离容器 1（bind-mount）结果
- 备份创建、校验、预检查均正常。
- 恢复调用返回 HTTP 500：Milvus 目录 rename 触发 PermissionError（Windows bind-mount 限制）。
- 恢复非原子：SQLite 已在磁盘切换，Milvus 切换失败，运行态 API 显示陈旧数据 → 混合不一致状态。
- 该失败由 Windows bind-mount 环境导致，不代表生产（named volume）行为。

## 隔离容器 2（named volume，与生产一致）结果
- P1 创建 KB + 上传文档（无凭据，索引失败已记录）+ 创建基线备份。
- P2 新增额外 KB（制造差异）。
- P3 校验 PASS；预检查 blocked=True（rollback_available 当时为 FAIL，因仅基线备份存在）。
- P3 恢复：status=PASS，replaced=sqlite/*, milvus/, uploads/，自动创建回滚备份 id=2。
- 恢复后磁盘 SQLite：integrity ok，KB 数回到基线（ISO2-KB 保留，ISO2-EXTRA 移除）。
- 重启容器后 API 正确反映恢复结果：ISO2-KB + Default Knowledge Base，ISO2-EXTRA 消失。

## 结论
- 生产存储形态（named volume）下，备份校验、预检查、恢复、回滚备份、重启后数据一致性均验证通过。
- 恢复非原子性：Milvus 切换若失败会在 SQLite 已切换后留下混合状态，且抛出未捕获异常返回 500（记录为稳定性待改进项，不阻断生产形态验证）。
