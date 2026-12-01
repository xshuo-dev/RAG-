# P12 Embedding 迁移评估与方案

- 时间：2026-11-30
- 分支：`fix/v2-provider-auth-validation`
- 状态：PASS（方案制定，未执行全量迁移）

## 一、现状

- 当前 `EMBEDDING_PROVIDER=local_hash`，`EMBEDDING_DIMENSION=1024`，向量标识 `local_hash:v1:1024`。
- 现有 Milvus 集合（`rag_chunks_v2` 等 4 个）向量维度为 **1024**，由 `local_hash` 生成。
- 目标云端模型 `text-embedding-v4` 同样支持 **1024** 维。

## 二、兼容性结论（关键）

**维度相同 ≠ 向量可混用。**

- `local_hash` 与 `text-embedding-v4` 是**完全不同的语义空间**：前者为确定性词法哈希（非语义模型），后者为云端语义嵌入。即使维度均为 1024，向量不可直接混用，否则检索质量失真。
- 因此从 `local_hash` 切换到 `text-embedding-v4` **必须对历史文档向量全量重新生成**，不能直接沿用旧向量。

## 三、迁移方案（分阶段、可回滚）

### 阶段 0：准备
- 确认有效 `DASHSCOPE_API_KEY` 并先验证 Embedding 真实调用（`probe embedding`）通过。
- 对当前 SQLite、Milvus、uploads 执行**完整备份**，保留回滚快照。
- 创建独立迁移测试知识库与测试文档，验证迁移链路。

### 阶段 1：迁移执行
- 将 `EMBEDDING_PROVIDER` 切换为 `dashscope`，`EMBEDDING_MODEL=text-embedding-v4`，维度保持 1024。
- 对全部历史文档**逐文档重新 Embedding + 重建索引**（复用项目已有 reindex 流程）。
- 确保新文档向量与新查询向量**使用同一 Provider 与同一版本**，避免版本混用。

### 阶段 2：校验
- 校验新向量维度 = 1024、集合规模与文档数一致。
- 用真实查询验证检索质量（Recall/Precision 不低于迁移前基线）。

### 阶段 3：回滚
- 任一环节失败：恢复阶段 0 的备份，`EMBEDDING_PROVIDER` 回切 `local_hash`，重新生成哈希向量或直接使用备份。

## 四、保护红线（本阶段遵守）

- **不擅自清空正式 Milvus 数据**。
- **不擅自执行不可逆全量重建**。
- **不把 local_hash 向量冒充云端 Embedding**。
- 迁移仅在凭据有效、备份就绪、用户授权后执行。

## 五、本阶段动作

仅完成**迁移评估与方案制定**，未执行任何全量迁移或数据改动，历史向量保持 `local_hash`，未发生混用。

## 六、结论

迁移方案完整、可回滚、明确禁止混用与不可逆操作。**PASS**（迁移执行依赖有效凭据与用户授权，届时再单独执行与验证）。
