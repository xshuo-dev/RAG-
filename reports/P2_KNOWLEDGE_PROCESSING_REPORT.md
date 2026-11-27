# P2 阶段报告：Knowledge Processing 与索引生命周期

- 日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 前置提交：P1 `e1a91d6`
- 数据库备份：`E:\RAG-Studio-Backups\20261127-pre-p2\`
- 真实模型：**BLOCKED**（本地集成使用明确标注的 `local_hash` 模拟向量）

## 1. 实施结果

| 能力 | 状态 | 证据 |
|---|---|---|
| Workspace / KnowledgeBase 数据边界 | **PASS** | 新表 + 默认作用域 + 用户只读成员回填 |
| DocumentVersion 版本链 | **PASS** | 版本号唯一、不可变内容哈希、状态与解析元数据 |
| Chunk 稳定 ID 与血缘 | **PASS** | `sha256(version/content/ordinal)`，page/section/kind/content_hash |
| 原子发布 | **PASS** | 成功写入后更新 active version；失败版本不进入活动集合 |
| 更新失败保留旧版本 | **PASS** | 服务测试 + 失败注入 |
| 回滚到旧版本 | **PASS** | 真实 API 回滚活动版本 2 -> 1 |
| 删除补偿 | **PASS** | 显式清理 manifest/chunks/versions/vectors/files |
| 重建索引接口 | **PASS** | 重新计算活动版本向量并重写索引 |
| Alembic 迁移 | **PASS** | 旧库 stamp -> 0002；fresh upgrade -> downgrade base -> upgrade |
| 旧数据兼容 | **PASS** | 原表保留；默认 KB 回填；无用户数据删除 |
| Milvus V2 索引 | **PASS** | `rag_chunks_v2` Collection 创建并真实写入 |
| 真实 Embedding | **BLOCKED** | 无 `DASHSCOPE_API_KEY` |
| 任务队列/异步 Worker | **FAIL** | 仍同步处理；崩溃恢复能力不足 |
| 多 KB 选择 UI/API | **PARTIAL** | 数据与访问函数已建立，管理 UI 在 P9 |

## 2. 数据模型

新增：

- `workspaces`
- `knowledge_bases`
- `knowledge_base_members`
- `document_versions`
- `chunks`
- `index_manifests`
- `documents` 向后兼容列：scope、active version、content hash、parser、quality、page、warnings、uploaded_by、updated_at

迁移版本：`0002_v2_knowledge`

## 3. 真实本地验证

| 步骤 | 结果 |
|---|---|
| 旧库副本 stamp `0001_legacy_baseline` -> upgrade `0002` | **PASS** |
| 新空库 upgrade head | **PASS** |
| 新空库 downgrade base | **PASS** |
| downgrade 后再次 upgrade head | **PASS** |
| API 上传样例 TXT | **PASS**，HTTP 201，status=ready，5 chunks |
| 解析元数据落库 | **PASS**，parser=plain_text，quality=1.0 |
| 上传第二版 | **PASS**，version 2 生效 |
| 回滚第一版 | **PASS**，active_version_id 回到 1 |
| 测试套件 | **PASS**，54 tests |
| Ruff | **PASS** |

证据级别：迁移、SQLite、Milvus Lite、文件系统与 API 为 `EV-I`；chunk/发布逻辑单元测试为 `EV-M`；向量生成为 `EV-S`（`local_hash`），不是真实 Embedding。

## 4. 已知风险

| 风险 | 状态 | 处理 |
|---|---|---|
| 同步处理阻塞上传请求 | **FAIL** | P8 前引入作业队列或独立 worker |
| 失败文件保留用于诊断 | **PARTIAL** | 需保留策略与清理审计 |
| 旧 legacy 向量集合仍保留 | **PASS（保护）** | 不删除历史数据；P3 切换 V2 检索后作为回滚资产 |
| 多进程同时触发迁移 | **NOT VERIFIED** | 部署时使用单次迁移 job |
| 生产 SQLite 并发 | **PARTIAL** | WAL 已启用；生产建议 PostgreSQL |

## 5. 回滚

- 代码回滚点：P1 `e1a91d6`
- 数据库回滚：从 `E:\RAG-Studio-Backups\20261127-pre-p2\app.db` 恢复
- Milvus 回滚：从同目录 `milvus.db\` 恢复
- 迁移已演练 `downgrade base` 与重新 `upgrade head`
