# Docker 重启与数据恢复验证报告（RCF-03）

- 项目：RAG Studio V2
- 执行时间：2026-12-02
- 最终镜像：`rag-studio-backend:latest` / `rag-studio-frontend:latest`
- 结论：**PASS**

## 1. 验证方式

使用真实 Docker 容器执行四轮快照：

1. baseline（重启前）
2. backend 单独重启
3. frontend 单独重启
4. backend + frontend 依次重启

每轮记录：

- 容器健康状态与启动时间
- `/api/health`、登录
- users / knowledge_bases / documents / chunks / probes / metric series / metric samples 数量
- Alembic 版本
- 前端首页 HTTP 状态

脚本：`reports/rc_final/evidence/docker_recovery.ps1`
证据：`reports/rc_final/evidence/docker_recovery.json`

未执行 `docker compose down -v`，未删除任何 volume、数据库、Milvus 集合或上传文件。

## 2. 数据快照

| 阶段 | users | KB | documents | chunks | probes | series | samples | Alembic | backend | frontend |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 17 | 3 | 5 | 8 | 1 | 94 | 2398 | 0008 | healthy | healthy |
| backend 重启后 | 17 | 3 | 5 | 8 | 1 | 94 | 2398 | 0008 | healthy | healthy |
| frontend 重启后 | 17 | 3 | 5 | 8 | 1 | 94 | 2492 | 0008 | healthy | healthy |
| 两者依次重启后 | 17 | 3 | 5 | 8 | 1 | 94 | 2586 | 0008 | healthy | healthy |

前端首页在每轮均为 HTTP 200。

## 3. 指标计数连续性

为避免“表存在但计数被清零”的误判，额外执行一次 backend 重启并对比持久化 HTTP 累计：

| 时点 | `http_requests_total` |
| --- | --- |
| 重启前 | 9483 |
| 重启后 | 9484 |

重启后计数从 9483 继续累加（新增一次登录请求），未归零。

## 4. 不变量检查

| 不变量 | 结果 |
| --- | --- |
| users 数量保持 | PASS |
| KB 数量保持 | PASS |
| documents 数量保持 | PASS |
| chunks 数量保持 | PASS |
| Probe 记录保持 | PASS |
| Metric series 未丢失 | PASS |
| Metric samples 未减少 | PASS |
| Alembic 版本不变 | PASS |
| 重启后登录正常 | PASS |
| 重启后前端可访问 | PASS |

## 5. 说明

- 重启使用 `docker restart`，容器重建使用 `docker compose up -d`，均保留 `rag-studio-data` volume。
- 重启期间未观察到数据丢失或迁移回退。
- 该验证覆盖单实例 Docker 部署；多副本、外部数据库场景未验证。

## 6. 状态

| 项目 | 状态 |
| --- | --- |
| backend 单独重启 | PASS |
| frontend 单独重启 | PASS |
| 依次重启 | PASS |
| 数据完整性 | PASS |
| 指标恢复 | PASS |
| 多副本恢复 | NOT VERIFIED |
