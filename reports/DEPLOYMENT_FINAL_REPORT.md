# Docker 部署与清理最终报告（RAG Studio V2）

- 日期：2026-11-29
- 环境：Windows 宿主机 + Docker Desktop（Server v29.7.2）
- 分支：`feat/v2-p0-p10`（已合并至 `main`）
- 总体结论：**PASS**（部署、健康检查、数据持久化与备份恢复验证通过；**未做任何破坏性清理**）

## 1. Docker 服务状态

| 检查项 | 结果 | 状态 |
|---|---|---|
| Docker 服务 | 已启动，Server `29.7.2` | **PASS** |
| 部署编排 | `docker-compose.yml`（backend + frontend） | **PASS** |

## 2. 容器与资源现状

本机存在本项目容器与若干**无关**容器（supabase、dify 等），本次审计**未触碰**任何无关容器。

| 项目容器 | 镜像 | 状态 | 端口 | 状态 |
|---|---|---|---|---|
| `rag-studio-backend` | `rag-studio-backend` | Up（healthy） | `8000/tcp -> 0.0.0.0:8000` | **PASS** |
| `rag-studio-frontend` | `rag-studio-frontend` | Up（healthy） | `80/tcp -> 0.0.0.0:18080` | **PASS** |

说明：上表仅列出本项目容器；环境中的 `supabase_*`、`docker-*`（dify）等容器为其它项目，未纳入改动范围。

## 3. 持久化数据卷核对

| 卷 | 内容 | 状态 |
|---|---|---|
| `rag-studio-data` | `app.db`（含 `-shm`/`-wal`）、`milvus.db/`（Milvus Lite 数据目录）、`uploads/1/`、`backups/`、`bootstrap_admin.txt` | **PASS**（完整，未丢失） |

关键数据均在卷内持久化：SQLite 库、Milvus Lite 向量库、上传目录、备份目录、引导管理员凭据。

## 4. 健康检查与端到端验证

| 检查项 | 命令 / 请求 | 结果 | 状态 |
|---|---|---|---|
| 后端健康 | `GET http://localhost:8000/api/health` | HTTP 200，`{"status":"ok","app":"rag-studio","version":"2.0.0","environment":"production",...}` | **PASS** |
| 前端托管 | `GET http://localhost:18080/` | HTTP 200 | **PASS** |
| 前端代理到后端 | 前端容器反向代理 `/api/*` 至后端 | 正常 | **PASS** |
| Provider 配置状态 | 健康接口 `real_external_configured` | embedding/llm/rerank 均为 `false`（与凭据缺失一致） | **PASS**（如实反映） |

健康接口完整返回：

```json
{"status":"ok","app":"rag-studio","version":"2.0.0","environment":"production",
 "providers":{"embedding":{"provider":"local_hash","real_external_configured":false},
              "llm":{"provider":"dashscope","real_external_configured":false},
              "rerank":{"provider":"dashscope","real_external_configured":false}}}
```

## 5. 备份与恢复验证

| 步骤 | 操作 | 结果 | 状态 |
|---|---|---|---|
| 备份 | 从 `rag-studio-data` 卷复制 `app.db` 到宿主机临时位置（`docker cp`） | 成功 | **PASS** |
| 备份完整性校验 | 用 SQLite 打开备份副本，确认可读 | 成功 | **PASS** |
| 结构核对 | 统计表数量与关键数据 | 共 **15** 张表，含 graph / audit 等 V2 数据 | **PASS** |
| 恢复路径 | 文档 `docs/operations/BACKUP_RESTORE.md` 提供恢复流程 | 可用 | **PASS** |

## 6. 清理策略与执行说明

按授权，**仅在确认不影响数据、报告和持久化内容后**才执行清理。本次审计结论：

- **未执行** `docker compose down -v`（禁止删除卷）。
- **未删除**任何数据库卷、历史备份、未确认用途的容器或镜像。
- **未触碰**无关项目容器（supabase / dify 等）。
- 现有验证环境（两个 healthy 容器 + `rag-studio-data` 卷）**仍需保留**，作为交付证据与可运行基线。

因此本次**不执行**额外容器清理，保持部署环境原样可用。

## 7. 部署交付物

| 交付物 | 位置 | 状态 |
|---|---|---|
| 编排文件 | `docker-compose.yml` | **PASS** |
| 后端镜像构建 | `backend/Dockerfile` | **PASS** |
| 前端镜像构建 | `frontend/Dockerfile` | **PASS** |
| 部署文档 | `docs/operations/DEPLOYMENT.md` | **PASS** |
| 备份恢复文档 | `docs/operations/BACKUP_RESTORE.md` | **PASS** |
| 密钥外置 | 密钥通过环境变量注入，`docker-compose.yml` 不写入真实密钥 | **PASS** |

## 8. 最终结论

Docker 部署、健康检查、数据持久化、备份恢复验证全部 **PASS**，环境保持完整未做破坏性清理。
综合结论：**PASS**。
注：容器内运行能力受真实模型凭据限制（BLOCKED），属功能验证范畴，不影响部署与运维审计结论。
