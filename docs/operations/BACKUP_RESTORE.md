# RAG Studio 备份与恢复手册（P8）

## 1. 需要备份的数据

RAG Studio 的持久化状态全部位于后端数据目录（容器内 `/app/data`，宿主为 `backend/data` 或数据卷 `rag-studio-data`）。

| 数据 | 路径 | 说明 |
|---|---|---|
| SQLite 数据库 | `/app/data/app.db` | 用户、知识库、文档版本、chunk、图实体/关系、审计、会话。 |
| Milvus Lite 向量库 | `/app/data/milvus.db/` | 向量索引（嵌入式，随目录整体备份）。 |
| 上传文件 | `/app/data/uploads/` | 已上传文档原始文件。 |
| 一次性管理员文件 | `/app/data/bootstrap_admin.txt` | 空库首次启动生成，恢复后如库为空会重新生成。 |

## 2. 备份策略

### 2.1 容器环境备份

先停止写入，再对数据卷做快照或拷贝，避免半写状态：

```bash
# 方式一：数据卷拷贝（在线，推荐日常）
docker compose stop backend
docker run --rm -v rag-studio-data:/data -v "$PWD/backups":/out alpine \
    tar czf /out/rag-studio-$(date +%Y%m%d-%H%M%S).tar.gz -C /data .
docker compose start backend
```

### 2.2 本地开发环境备份

```bash
# 复制整个数据目录（含 SQLite、Milvus、上传）
cp -r backend/data "E:/RAG-Studio-Backups/$(date +%Y%m%d-%H%M%S)"
```

> 历史实践：P5 迁移前已对 `backend/data/app.db` 做快照备份，见 `E:\RAG-Studio-Backups\20261128-pre-p5-graph\app.db.pre-0004`。破坏性迁移前必须备份。

### 2.3 备份校验

备份后验证可读，避免“备份成功但无法恢复”：

```bash
tar tzf backups/rag-studio-<timestamp>.tar.gz | head   # 能列出文件即完整
```

## 3. 恢复流程

### 3.1 容器环境恢复

```bash
# 1. 停止服务
docker compose down

# 2. 恢复数据卷（先清空目标卷或使用新卷）
docker run --rm -v rag-studio-data:/data -v "$PWD/backups":/out alpine \
    sh -c "rm -rf /data/* && tar xzf /out/rag-studio-<timestamp>.tar.gz -C /data"

# 3. 重新启动（启动时会校验迁移版本，无需手动 downgrade）
docker compose up -d
```

### 3.2 本地开发环境恢复

```bash
# 1. 停止后端进程
# 2. 用备份覆盖数据目录
rm -rf backend/data
cp -r "E:/RAG-Studio-Backups/<timestamp>" backend/data
# 3. 重新启动后端
```

## 4. 数据库迁移回滚

迁移回滚仅用于紧急排障，需先确认无新数据依赖新表结构。

```bash
docker compose exec backend python -m alembic downgrade -1
```

> 风险提示：`0004_graph_rag` 回滚会删除图实体/关系表及其数据。回滚前必须完成数据备份。回滚后如需重建图，重新发布对应文档版本即可。

## 5. 恢复后验证

恢复完成后逐项确认：

- `GET /api/health` 返回 `status=ok`。
- `docker compose ps` 两个服务为 `healthy`。
- 登录管理员账号成功，可访问知识库与文档列表。
- 历史文档与问答会话数据完整（抽查若干记录）。
- 向量检索可用：对已索引文档执行一次检索，返回来源。

## 6. 保留策略与建议

- 至少保留最近 7 天的每日备份与每次破坏性迁移前的快照。
- 备份介质与生产数据隔离存放，访问权限与生产一致。
- 定期演练恢复流程（“可备份 ≠ 可恢复”），并记录演练结果。
