# 登录跳转问题修复验证

日期：2026-12-02
分支：`fix/v2-provider-no-credit-mode`
环境：前端 `http://localhost:18080`，后端 `http://localhost:8000`（Docker Compose）

## 现象

登录页提交后停留在 `/login`，无可见反馈；用户误以为“登录不跳转”。

## 根因

| # | 根因 | 证据 |
|---|---|---|
| 1 | 提交口令与数据库不一致（历史口令已变更） | 后端审计日志 `auth.login result=failure`，HTTP 401 |
| 2 | 全局 401 拦截器对登录接口也执行整页跳转，错误提示被刷新覆盖 | `frontend/src/api/request.js` |
| 3 | 密码输入未去除首尾空白/换行 | `frontend/src/views/LoginView.vue` |
| 4 | `index.html` 被 Nginx 长缓存，浏览器可能加载旧 bundle | 旧 `index-xuu24WEK.js` vs 新 `index-D-tFq_95.js` |
| 5 | 运行数据位于 Docker 卷 `rag-studio-data`，宿主机 `backend/data` 仅为旧副本，口令文件不同步 | `docker inspect` 挂载信息 |

## 修复内容

- `frontend/src/views/LoginView.vue`：提交前对用户名、密码、确认密码执行 `trim()`。
- `frontend/src/api/request.js`：登录请求的 401 不再触发整页跳转，保留表单错误提示；其他业务接口 401 仍清除 token 并跳转登录页。
- `frontend/nginx.conf`：`/index.html` 返回 `Cache-Control: no-cache, no-store, must-revalidate`；带 hash 的静态资源继续长缓存，并补齐安全响应头。
- 管理员口令通过项目自带 `python -m app.cli rotate-admin --generate` 轮换，只更新 `users` 表一行；未删除、未重建任何知识库、文档、向量集合或备份。

## 验证结果

| 检查项 | 结果 | 证据 |
|---|---|---|
| 错误口令停留登录页并显示错误提示 | PASS | 浏览器停留 `/login`，页面出现“用户名或密码错误” |
| 口令带首尾换行/空格仍可登录 | PASS | `admin` 登录成功跳转 `/admin` |
| 正确口令登录跳转 | PASS | `http://localhost:18080/admin`，`localStorage.token` 存在 |
| 新 bundle 加载 | PASS | 页面加载 `assets/index-D-tFq_95.js` |
| `index.html` 禁缓存 | PASS | 响应头 `Cache-Control: no-cache, no-store, must-revalidate` |
| 前端 lint / 单测 / 构建 | PASS | `npm run lint`、`npm test`（6 passed）、`npm run build` |
| 后端健康 | PASS | 容器 healthy，`/api/health` HTTP 200 |

## 备注

- 运行态管理员口令文件为容器内 `/app/data/bootstrap_admin.txt`（Docker 卷），宿主机 `backend/data/bootstrap_admin.txt` 为旧副本，不作为运行态凭据来源。
- 本次验证未读取或输出任何 API Key；报告不包含管理员口令。
- 验证过程中创建的临时诊断用户已删除，未影响业务数据。
