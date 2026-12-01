# P16 — Embedding 向量版本隔离与迁移（完成报告）

阶段分支：`feat/v2-completion-p16-embedding`
基线提交：`f3eae0a`（P15）

## 目标
在不破坏现有索引、不改变集合维度、不删除任何数据的前提下，建立 embedding
向量版本的物理隔离与完整迁移工具，避免不同 Provider/维度的向量混入同一向量空间。

## 核心问题（改造前缺陷）
- 所有 embedding profile 的向量写入**同一个** `rag_chunks_v2` 集合。
- 切换 Embedding Provider 会改变向量空间，但代码没有隔离，
  会导致不同向量空间的向量混用，检索结果失真，且无法安全迁移。
- 无迁移工具：切换云端 Embedding 需要手工重建索引，风险高、不可回滚。

## 交付内容

### 1. 向量集合按 profile 物理隔离（`app/core/milvus.py`）
- 新增 `profile_collection_name(profile)`：把 profile 映射为独立物理集合。
  - `local_hash:v1:1024` → 复用既有 `rag_chunks_v2`（保留历史数据）
  - `dashscope:text-embedding-v4:1024:v1` → `rag_chunks_v2__dashscope_text_embedding_v4_1024_v1`
- 新增 `active_collection()`：返回当前生效 profile 对应的集合。
- V2 索引写入/删除/检索（`insert_index_chunks` / `delete_index_version` /
  `delete_index_document` / `search_dense_index` / `search_sparse_index` /
  `search_index`）统一改用当前 profile 集合，**写入与检索使用同一集合，杜绝混用**。
- 语义缓存（`semantic_cache_v2`）同样按 profile 隔离，避免查询向量跨向量空间污染。
- `init_collections()` 自动创建并加载当前 profile 对应的集合。

### 2. 迁移工具（`app/services/embedding_migration.py`）
完整 8 步流程，每步可校验、失败自动回滚：
1. **备份**：复用 `backup_service.create_backup`，备份 SQLite + Milvus + 上传文件。
2. **建新集合**：按目标 profile 创建物理隔离集合。
3. **读取源**：从源集合读取全部版本化分块（不改动源数据）。
4. **重嵌入**：切换到目标 Provider 后逐批生成向量，校验维度一致。
5. **写入目标**：批量写入新集合。
6. **校验**：比对源/目标分块数量。
7. **切换**：持久化目标 embedding 配置。
8. **回滚**：任一失败恢复原配置、删除目标集合，源数据完整。

- 无真实凭据时，真实嵌入调用返回 **BLOCKED**，不伪造成功。
- 红线遵守：绝不清除/重建生产集合，不删除知识库与上传文件。

### 3. 管理接口与 CLI
- `POST /api/embedding-migration/run`（管理员）：执行迁移。
- `POST /api/embedding-migration/preview`（管理员）：返回迁移计划不执行。
- `python -m app.cli migrate-embedding --target-provider dashscope --target-model text-embedding-v4`

### 4. Schema（`app/schemas/management.py`）
- `MigrationRunIn`、`MigrationStepOut`，暴露源/目标 profile、集合、备份与状态。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | PASS |
| 后端全量测试 | `python -m pytest -q` | PASS（164 passed） |
| 迁移专项测试 | `pytest tests/test_embedding_migration.py` | PASS（4 passed） |

专项测试覆盖：
- profile → 物理集合映射与隔离。
- `active_collection` 随 provider 切换。
- 迁移计划源/目标正确。
- 无凭据时迁移 **BLOCKED** 并安全回滚，**源集合数据保持完整**。

## 结论
- 向量版本隔离与迁移工具：**PASS**
- 单元/集成测试与静态检查：**PASS**
- 真实云端 Embedding 调用：**BLOCKED**（DASHSCOPE_API_KEY 无效，401，未伪造）
- 生产集合迁移实测：**NOT VERIFIED**（需有效凭据 + 授权后才在隔离环境执行）

## 约束遵守
- 未改变任何集合维度；未删除/重建生产 Milvus 集合。
- 未清除现有知识库、上传文件与备份。
- `local_hash` 仍明确标注为模拟能力，未冒充真实语义 Embedding。