# MASTER — 已知限制与阻塞项

日期：2026-12-01
本文件只列真实存在的限制，不隐瞒、不美化。

## BLOCKED（外部条件）

1. **DashScope 凭据无效（HTTP 401 invalid_api_key）**
   - 影响：LLM 回答、云端 Embedding、云端 Rerank、OCR、Judge 的真实调用。
   - 影响范围：P15/P16/P17/P18/P23 的真实能力验收。
   - 处理：用户需在 DashScope 控制台提供有效 Key 并写入 `backend/.env`。

2. **云端 Embedding 未迁移**
   - 现状：`local_hash:v1:1024`（模拟能力，非语义模型）。
   - 影响：语义检索质量不代表生产水平。
   - 处理：凭据有效后按 P16 迁移工具备份→重建→校验→切换，禁止混用向量空间。

3. **npm 依赖审计不可用**
   - 现状：npm 镜像未实现 `/-/npm/v1/security/*`。
   - 影响：前端依赖漏洞未自动扫描。
   - 处理：切换官方 registry 或使用离线漏洞库后重扫。

## NOT VERIFIED（未验证）

4. **Playwright 登录后 11 页逐页内容验收**
   - 已完成：未登录 11 路由重定向（11/11 PASS）、登录页渲染与后端连通。
   - 未完成：登录后各页真实数据/交互（本阶段无授权测试凭据，且未重建运行镜像）。

5. **运行中镜像与最新代码一致性**
   - 现状：`rag-studio-backend`/`rag-studio-frontend` 容器运行时间较长，
     未在 P24 重新构建部署（本阶段为只读验收，禁止部署）。
   - 影响：线上容器可能未包含 P15–P23 全部改动。
   - 处理：发布前需按部署文档重建并回归。

6. **长时运行/内存泄漏/连接泄漏**
   - 已完成：短时隔离性能与并发嵌入。
   - 未完成：长时间 soak 测试与重启持久化复测（未在隔离环境执行）。

## PARTIAL（部分完成）

7. **日志通用脱敏**
   - 现状：结构化日志仅记录白名单字段，关闭 uvicorn access 日志；
     无通用“任意消息中的密钥掩码”过滤器。

8. **成本指标**
   - 现状：Observability 显示 Token 与缓存命中率；未接入计价模型，成本如实标注“未接入计价”。

9. **Rerank 降级延迟**
   - 现状：凭据无效时 `hybrid_rerank` 每条查询先发起一次失败外部调用（约 150ms）再降级 lexical。
   - 建议：增加鉴权失败熔断/冷却，避免重复失败往返。

## 非限制（已正确标注）

- `local_hash` 在 Provider 状态中 `degraded=true`，未冒充真实云端 Embedding。
- Agent 抽取式回答 `trace.llm.attempted=false`，未虚构 LLM 调用。
- 未发生真实 OCR/Judge 时状态保持 BLOCKED/NOT VERIFIED。
