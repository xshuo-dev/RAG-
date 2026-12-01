# P14 Docker 与运行验收

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`
- 状态：PASS

## 一、Compose 服务状态

| 服务 | 状态 | 健康 |
| --- | --- | --- |
| rag-studio-backend | running | **healthy** |
| rag-studio-frontend | running | **healthy** |

## 二、持久卷与数据

- 命名卷 `rag-studio-data` 承载后端持久化。
- `/app/data` 目录包含：`app.db`(+wal/shm)、`milvus.db`、`uploads/`、`backups/`、`bootstrap_admin.txt`。
- **SQLite 持久化**：`PRAGMA integrity_check = ok`。
- **Milvus 持久化**：4 个集合 `document_chunks / rag_chunks_v2 / semantic_cache / semantic_cache_v2`。
- **文件上传持久化**：uploads 目录 5 个子目录（历史上传）。

## 三、服务重启数据保留

- 持久数据位于命名卷，容器重建不丢数据（P13 隔离环境与生产环境均验证卷挂载一致性）。

## 四、环境变量与密钥安全

- 密钥通过 `backend/.env` + `env_file` 注入，不写入 `docker-compose.yml`。
- 容器内凭据已注入（Key 长度 35），但为无效凭据（见能力矩阵）。
- 未执行破坏性操作（无 `down -v`、无删除卷）。

## 五、健康检查

- `GET /api/health` → 200，返回 providers 配置状态。

## 六、结论

Docker 双服务健康，SQLite/Milvus/上传/备份均持久化，卷安全，健康检查通过。**PASS**。
