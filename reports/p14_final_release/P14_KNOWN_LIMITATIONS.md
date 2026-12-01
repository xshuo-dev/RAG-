# P14 已知限制与缺陷

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`

## 一、外部凭据阻塞（BLOCKED）

| 限制 | 影响 | 责任范围 | 解除条件 |
| --- | --- | --- | --- |
| `DASHSCOPE_API_KEY` 无效（401 invalid_api_key） | LLM 真实生成、云端 Rerank、Judge 评估、OCR 云能力不可用 | 用户/运维（更换有效 Key） | 控制台获取有效 Key，更新 `backend/.env`，重启后端 |

此为**外部条件限制**，代码侧已具备正确的错误识别与降级能力。

## 二、已修复的历史缺陷（P11 处理）

- **备份恢复非原子性**：修复前 Milvus 切换失败会留下 SQLite/Milvus 混合状态并抛 500。P11 已重写为 Journal 事务式状态机，含回滚、并发保护、崩溃恢复、一致性校验，**已解决**。

## 三、设计层面限制（非缺陷）

- **跨组件恢复非分布式原子事务**：SQLite/Milvus/uploads 通过 Journal+回滚保证「全切或全回滚」，但受进程文件句柄限制，SQLite 最终生效需重启后端、Milvus 需重建连接。已在接口 note 明确，属受控一致性边界。
- **Windows bind-mount 恢复**：rename 失败会降级 copy 完成切换，但 bind-mount 非生产形态（生产为 named volume），已验证生产形态通过。
- **Embedding 为 local_hash 降级**：当前为确定性哈希，非语义模型，检索为词法级质量；切换云端需全量重嵌入（方案见 P12，未执行）。

## 四、未验证项（NOT VERIFIED）

- OCR 云端能力、Judge 指标——依赖有效凭据，未真实验证。
- 真实磁盘空间耗尽（ENOSPC）恢复路径——仅代码路径覆盖，未真实注入。

## 五、结论

唯一阻断性限制为外部凭据；历史恢复缺陷已修复；其余为已声明的设计边界。
