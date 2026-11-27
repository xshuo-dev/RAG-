# RAG Studio

专业级 RAG / Agentic RAG 平台。当前仓库保留了原始 FastAPI + Vue 3 + SQLite + Milvus Lite 系统，并在独立分支上逐步升级。

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
# 生成并填入 JWT_SECRET（至少 32 位）
python -c "import secrets; print(secrets.token_urlsafe(48))"

Set-Location frontend
npm ci
Set-Location ..

.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```

- 前端：<http://127.0.0.1:5173>
- 健康接口：<http://127.0.0.1:8000/api/health>
- 首次管理员口令：`backend\data\bootstrap_admin.txt`（gitignored；登录后立即修改并删除）

## 验证

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests

Set-Location ..\frontend
npm run lint
npm test
npm run build
npm audit --audit-level=high
```

真实 DashScope Embedding/LLM/Rerank 需要负责人提供凭据和预算。没有凭据时相关结果为 **BLOCKED**，本地确定性 provider 只能标记为模拟测试。

## 文档

- [恢复审计](reports/RESTORATION_AUDIT.md)
- [架构](docs/architecture/RAG_STUDIO_ARCHITECTURE.md)
- [路线图](docs/roadmap/RAG_STUDIO_ROADMAP.md)
- [阶段编号映射](docs/roadmap/V2_PHASE_MAPPING.md)
- [配置说明](docs/operations/CONFIGURATION.md)
