# RAG Studio 部署手册（P8）

## 1. 部署概览

RAG Studio 采用 Docker Compose 编排两个服务：

- **backend**：FastAPI + SQLite + Milvus Lite（嵌入式，无需独立向量库）。容器启动时自动执行 `alembic upgrade head`。
- **frontend**：Vue 3 构建产物由 nginx 托管，并把 `/api/` 反向代理到 backend。

数据持久化在 `rag-studio-data` 数据卷（`/app/data`），包含 SQLite、Milvus、上传文件、备份。

## 2. 前置条件

- Docker Engine 29.x + Docker Compose v2。
- 至少 4GB 可用内存（Milvus Lite + faiss）。
- 有效凭据（如启用真实模型）：`DASHSCOPE_API_KEY`。未配置时模型调用为 **BLOCKED**，其余功能可用。

## 3. 配置密钥

敏感配置通过 `backend/.env` 注入，**不要写入 `docker-compose.yml` 或提交到 Git**。

```bash
# 生成强 JWT 密钥（>=32 位）
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

在 `backend/.env` 中至少配置：

```dotenv
JWT_SECRET=<上述生成的随机值>
DASHSCOPE_API_KEY=<可选，留空则模型调用 BLOCKED>
```

`JWT_SECRET` 少于 32 位或为占位值时，后端启动会直接失败（安全红线）。

## 4. 构建与启动

```bash
# 构建镜像并后台启动
docker compose up -d --build

# 查看状态（两个服务应为 healthy）
docker compose ps

# 查看日志
docker compose logs -f backend
docker compose logs -f frontend
```

默认端口：

- 后端：`http://127.0.0.1:8000`（健康检查 `GET /api/health`）。
- 前端：`http://127.0.0.1:18080`（nginx 入口，含 `/api/` 代理）。

若宿主 8080 端口被占用，前端默认使用 `18080`；可用环境变量覆盖：

```bash
FRONTEND_PORT=8081 docker compose up -d
```

## 5. 首次登录与管理员引导

空库首次启动会生成一次性随机管理员口令，写入容器卷内 `backend/data/bootstrap_admin.txt`（已 gitignore）。

```bash
# 读取一次性口令
docker compose exec backend cat /app/data/bootstrap_admin.txt
```

用返回的 `username`/`password` 登录，**登录后立即修改密码**，并删除该一次性文件。

如需预先指定管理员口令，在 `backend/.env` 配置 `ADMIN_INITIAL_PASSWORD`（至少 10 位、非弱口令）。

## 6. 健康检查与运维

```bash
# 后端健康
curl http://127.0.0.1:8000/api/health

# 经代理健康
curl http://127.0.0.1:18080/api/health

# 指标（Prometheus，需管理员）
curl -H "Authorization: Bearer <token>" http://127.0.0.1:8000/metrics

# 停止 / 重启 / 下线
docker compose stop
docker compose restart backend
docker compose down
```

## 7. 配置更新流程

修改 `backend/.env` 后需重建后端容器使其生效：

```bash
docker compose up -d --force-recreate backend
```

修改后端代码或 `requirements.txt` 后，重新构建镜像：

```bash
docker compose up -d --build
```

数据库结构变更须新增 Alembic 迁移，容器启动会自动应用，禁止直接修改已发布数据。

## 8. 生产硬化清单（未完成项）

以下为生产上线前仍需补齐的项，当前未实现，**不得视为已完成**：

- TLS/HTTPS 终止（当前仅内网 HTTP）。
- 分布式限流（当前为单机内存滑动窗口，多副本需切换 Redis）。
- 密钥管理服务（KMS/Vault，当前依赖 `.env` 注入）。
- 反向代理层访问控制与 WAF。
- 镜像漏洞扫描与基础镜像升级策略。
