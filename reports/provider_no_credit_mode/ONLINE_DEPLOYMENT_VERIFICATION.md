# 在线部署与验收报告（DeepSeek Provider）

- 验收日期：2026-12-01
- 项目：`E:\RAG-Studio`
- 分支：`fix/v2-provider-no-credit-mode`
- 部署 Commit：`22b5755de331212c6f818acc88ff817b78b088b8`
- 前端入口：`http://localhost:18080/`
- 后端入口：`http://localhost:8000/`
- 真实付费调用：**无**（DeepSeek 返回 402，未产生费用）

## 1. 配置落地

修改前已备份 `backend/.env` 到：

```text
E:\RAG-Studio\.runtime\env-backup-20261201-221409.bak
```

该目录已被 `.gitignore` 忽略，不会进入 Git。

本次仅修改以下 5 个键（未输出任何值）：

| 配置项 | 变更 |
| --- | --- |
| `LLM_PROVIDER` | `dashscope` → `deepseek` |
| `DEEPSEEK_API_KEY` | 新增，取原 `DASHSCOPE_API_KEY` 的值 |
| `DASHSCOPE_API_KEY` | 清空 |
| `DEEPSEEK_BASE_URL` | 新增 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 新增 `deepseek-chat` |

依赖确认：

- `EMBEDDING_PROVIDER=local_hash`，不依赖 DashScope Key；
- `RERANK_PROVIDER=dashscope`、OCR、Judge 依赖 DashScope Key；
- 清空后三者分别显示 `BLOCKED` / `NOT VERIFIED`，Rerank 检索自动降级 lexical；
- 未把 DeepSeek Key 留在 `DASHSCOPE_API_KEY`，避免再次出现 401。

## 2. 镜像与容器

| 项目 | 值 |
| --- | --- |
| backend 镜像 | `sha256:48482b54be4557a7d7c0f52e86a3ba88c1fd1189311d43275c42389eb6feb533` |
| backend 构建时间 | `2026-12-01 22:14:31`（Asia/Shanghai） |
| backend 启动时间 | `2026-12-01 22:14:35` |
| backend 健康 | `healthy` |
| frontend 镜像 | `sha256:8dd3d081fb9dbbec9b460bf2fd58d5b44632a6c2ab330fcc0a23d0525145f4f3` |
| frontend 构建时间 | `2026-12-01 22:20:30` |
| frontend 健康 | `healthy` |

说明：首次检查发现运行中的 frontend 镜像早于当前提交，缺少“重置熔断”按钮与新状态提示，
因此同时重建了 frontend 镜像。未执行 `docker compose down -v`，未删除任何 volume。

### 运行代码一致性

| 文件 | 宿主机与容器 SHA256 一致 |
| --- | --- |
| `app/services/rerank.py` | PASS |
| `app/services/llm.py` | PASS |
| `app/services/provider_gateway.py` | PASS |
| `app/api/models.py` | PASS |

前端：容器实际返回 `assets/index-tfIwi7f1.js`，与当前提交构建的 `frontend/dist/index.html` 完全一致。

### 环境变量传递

容器内存在以下变量名（仅检查存在性，不输出值）：

```text
DEEPSEEK_API_KEY
DEEPSEEK_BASE_URL
DEEPSEEK_MODEL
DASHSCOPE_API_KEY      （值为空）
DASHSCOPE_BASE_URL
LLM_PROVIDER
LLM_MODEL
EMBEDDING_PROVIDER
RERANK_PROVIDER
```

`JUDGE_MODEL` / `OCR_MODEL` 未写入 `.env`，使用代码默认值 `qwen-plus` / `qwen-vl-plus`。

## 3. 健康接口

`GET http://127.0.0.1:8000/api/health` → HTTP 200：

```json
{
  "status": "ok",
  "environment": "production",
  "providers": {
    "embedding": {"provider": "local_hash", "real_external_configured": false},
    "llm": {"provider": "deepseek", "model": "deepseek-chat", "real_external_configured": true},
    "rerank": {"provider": "dashscope", "real_external_configured": false}
  }
}
```

## 4. Provider 在线 Probe

执行方式：Playwright 真实登录 → `/models` → LLM 行“连接测试”。

### 结果

| 字段 | 值 |
| --- | --- |
| HTTP 状态 | 200 |
| `state` | `QUOTA_EXHAUSTED` |
| `error_code` | `provider_quota` |
| `error_category` | `quota` |
| `configured` | `true` |
| `latency_ms` | 587.404 |
| `detail` | 账户额度或余额不足，请检查账户额度与计费。 |

后端日志独立证据：

```text
HTTP Request: POST https://api.deepseek.com/chat/completions "HTTP/1.1 402 Payment Required"
```

结论：

- Base URL 正确：请求发往 `api.deepseek.com`；
- 模型名称正确：`deepseek-chat`；
- Key 传递正确：返回额度错误而不是 401；
- 错误分类正确：`402 / Insufficient Balance` → `QUOTA_EXHAUSTED`；
- **未**伪造 `AVAILABLE` 或 `PASS`。

在线过程中共触发 2 次 LLM 探测（旧前端镜像一次、新前端镜像一次），两次均为 402，无费用。

## 5. 页面验收

证据：`evidence/playwright_online.json`、`evidence/playwright_online.cjs`

| 项目 | 结果 |
| --- | --- |
| Console errors | 0 |
| Page errors | 0 |
| Failed requests | 0 |
| 截图数量 | 6 |

### Models 页面

- LLM：`deepseek` / `deepseek-chat` / 已配置 / `CONFIGURED`；
- Embedding：`local_hash` / `DEGRADED` / “降级”，明确标注“本地确定性哈希嵌入（模拟能力，非语义模型）”；
- Rerank：`dashscope` / `BLOCKED`，说明 `DASHSCOPE_API_KEY 未配置`；
- OCR：`BLOCKED`；
- Judge：`NOT VERIFIED`；
- 模型目录：`deepseek-chat` 标记“当前”，`qwen-*` 与 `deepseek-*` 分属不同 Provider；
- Rerank 熔断卡片：`closed`，失败 `0 / 3`；
- “重置熔断”按钮：点击后 API 返回 200，状态仍为 `closed`，提示“Rerank 熔断已重置”。

### Observability 页面

- 成本估算：`UNKNOWN`（未配置单价，不虚构金额）；
- LLM Token 总数：`0`（本阶段没有业务 LLM 调用）；
- 计数器包含本次 `POST /api/models/providers/probe` 与 `POST /api/models/providers/rerank/reset`；
- Provider 概览与 Models 页面状态一致。

### 截图

```text
reports/provider_no_credit_mode/screenshots/online_01_login.png
reports/provider_no_credit_mode/screenshots/online_02_after_login.png
reports/provider_no_credit_mode/screenshots/online_03_models_before.png
reports/provider_no_credit_mode/screenshots/online_04_models_after_probe.png
reports/provider_no_credit_mode/screenshots/online_05_models_circuit.png
reports/provider_no_credit_mode/screenshots/online_06_observability.png
```

## 6. 数据与卷

- 未删除任何 Docker volume；
- 未执行 `docker compose down -v`；
- 未执行手工数据库迁移或数据删除；
- 启动时 Alembic 版本已为最新 `0006_settings_backup`，无待执行迁移。

运行卷内数据（验收时快照）：

| 表 | 数量 |
| --- | --- |
| users | 15 |
| knowledge_bases | 3 |
| documents | 5 |
| chunks | 11 |
| conversations | 8 |
| messages | 9 |
| evaluation_datasets | 2 |

登录、Probe、熔断重置会按产品设计写入审计事件，属于正常审计记录，不是数据破坏。

## 7. 发现的问题（未修复）

| 问题 | 影响 | 说明 |
| --- | --- | --- |
| 管理员登录后跳转 `/admin` 为 404 | 中 | 前端路由不存在 `/admin`，登录成功但落到 404 页；侧边栏仍可用，可直接访问 `/models`。属既有问题，本阶段未修改代码 |
| Probe 结果不持久 | 低 | Probe 返回 `QUOTA_EXHAUSTED`，但表格刷新后回到 `CONFIGURED`，因为状态未缓存；Toast 正确显示了额度不足 |
| 模型目录 qwen 行显示 `CONFIGURED` | 低 | 目录“状态”列使用 Provider 类型状态；`ModelOut.configured` 已按模型 Provider 计算但前端未展示，DashScope Key 为空时仍显示 `CONFIGURED` |

## 8. 最终状态

| 项目 | 结论 |
| --- | --- |
| 配置落地（Provider / Key / URL / 模型） | **PASS** |
| 后端镜像重建与健康检查 | **PASS** |
| 运行代码与 Commit 一致 | **PASS** |
| DeepSeek 真实 Probe | **PASS（返回 QUOTA_EXHAUSTED，分类正确）** |
| Models 页面 | **PASS（存在上述 2 个显示限制）** |
| Observability 页面 | **PASS** |
| Console / 网络错误 | **PASS（0 错误）** |
| DeepSeek 真实回答能力 | **BLOCKED**（账户额度耗尽） |
| DashScope Embedding / Rerank / OCR | **BLOCKED**（无独立 Key） |
| DashScope Judge | **NOT VERIFIED** |
| 生产发布 | **NO**（额度未恢复，真实生成未验证） |

本阶段未推送、未合并 `main`、未部署外部生产环境。
