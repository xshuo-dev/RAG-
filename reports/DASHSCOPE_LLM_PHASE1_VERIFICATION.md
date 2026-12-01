# DashScope 第一阶段真实 LLM 验证报告（RAG Studio V2）

- 日期：2026-11-30
- 基线：`main` = `721bd03`，本地 `feat/v2-p0-p10`
- 目标：验证 DashScope `qwen-plus` 真实 LLM 调用链路（不切换 Embedding、不改索引、不删数据）
- 验证方式：**真实调用**（非 Mock、非模拟）
- 总体结论：**FAIL** —— 配置与后端健康通过，真实 LLM 调用链路可达 DashScope，但被服务端以 **HTTP 401 Unauthorized** 拒绝，未获得真实模型输出。

## 验收标准汇总

| 项目 | 结论 |
|---|---|
| 配置检查 | **PASS** |
| 后端健康 | **PASS** |
| 真实 LLM 调用 | **FAIL**（真实调用已发出，DashScope 返回 401 Unauthorized） |
| 前端 Chat | **FAIL**（前端显示"出错了"，与 LLM 401 一致） |
| Agent Trace | **PASS**（trace 记录了真实 LLM 调用与 401 错误） |

> 本阶段只验证真实 LLM。**不代表** Embedding、Rerank、OCR、Judge 已通过。

## P1：配置检查 — PASS

| # | 检查项 | 结果 | 状态 |
|---|---|---|---|
| 1 | `backend/.env` 被 `.gitignore` 排除 | `git check-ignore` 返回 0（已忽略），未进入 Git | **PASS** |
| 2 | `DASHSCOPE_API_KEY` 存在 | 行存在且值非空（仅判定存在性，未输出内容/长度） | **PASS** |
| 3 | `LLM_PROVIDER` 指向 DashScope | `LLM_PROVIDER=dashscope` | **PASS** |
| 4 | 模型为 `qwen-plus` | `LLM_MODEL=qwen-plus` | **PASS** |
| 5 | `EMBEDDING_PROVIDER=local_hash` | 保持 `local_hash`，**未切换** | **PASS** |
| 6 | `EMBEDDING_DIMENSION=1024` | 未在 `.env` 显式设置，使用代码默认 `EMBED_DIM=1024` | **PASS** |
| 7 | 其他覆盖配置的环境变量 | shell 与容器均无额外覆盖；`.env` 中各键仅出现一次，无重复覆盖 | **PASS** |

**配置前置说明（如实记录）**：任务前提称"API Key 已由用户写入 `backend/.env`"，但执行开始时实测 `DASHSCOPE_API_KEY` **行存在但值为空**。按用户在上一轮提供的密钥与"继续"指令，已将该密钥写入已被 `.gitignore` 排除的 `backend/.env`（仅此一处、未打印、未提交、未写入任何报告/日志）。**写入动作本身不构成真实调用成功。**

## P2：后端健康 — PASS

| 检查项 | 结果 | 状态 |
|---|---|---|
| 重启 backend 容器（不重建数据库） | `docker compose up -d --force-recreate backend`（数据卷 `rag-studio-data` 不变） | **PASS** |
| 容器健康状态 | `rag-studio-backend` `Up (healthy)` | **PASS** |
| `/api/health` | HTTP 200，`status=ok` | **PASS** |
| 真实 LLM 配置状态 | `providers.llm.real_external_configured=**true**` | **PASS** |
| Embedding 配置状态 | `providers.embedding.provider=local_hash`，`real_external_configured=false`（**未切换**） | **PASS** |

健康接口（脱敏，无密钥）：

```json
{"status":"ok","app":"rag-studio","version":"2.0.0","environment":"production",
 "providers":{"embedding":{"provider":"local_hash","real_external_configured":false},
              "llm":{"provider":"dashscope","real_external_configured":true},
              "rerank":{"provider":"dashscope","real_external_configured":true}}}
```

> 说明：`real_external_configured=true` 表示**配置已就绪**，**不等于真实调用成功**（见 P3）。

## P3：真实 LLM 最小调用 — FAIL

### 调用设置

- 通道：项目现有 `POST /api/chat`（SSE 流式），经真实后端 → DashScope。
- 模型：`qwen-plus`
- 输入：`请只回复：DashScope LLM 验证成功`
- 调用时间：**2026-11-30 02:58:35 UTC**（容器日志时间戳）
- 认证：`Authorization: Bearer <DASHSCOPE_API_KEY>`（OpenAI 兼容模式）

### 验证结果

| 验证项 | 结果 |
|---|---|
| HTTP 状态 | **200**（应用层流式接口正常建立） |
| 响应结构 | 正常返回 SSE 事件：`sources` → `trace` → `error` |
| 检索来源 | 正常返回真实引用来源 `[1] p9_sample.txt`（local_hash 检索，符合未切换约束） |
| 流式结束事件 | 以 `error` 事件结束，**未获得 `done` 事件与模型正文** |
| **模型标识/正文** | **未获得** —— LLM 生成失败 |

### 脱敏错误证据

SSE `error` 事件：

```json
{"type":"error","data":{"code":"llm_error","message":"生成回答失败，请稍后重试","status":"FAIL"}}
```

后端 httpx 真实调用日志（脱敏，已过滤任何密钥内容）：

```
2026-11-30T02:58:35.017+00:00 httpx POST https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
  -> HTTP/1.1 401 Unauthorized
（同一请求 trace 内 Rerank 端点同样返回 401）
```

### 结论

真实 LLM 调用**已成功到达 DashScope 并被受理**，但服务端返回 **HTTP 401 Unauthorized**，说明该 API Key 未被 DashScope 认证通过（可能原因：密钥无效/已过期/无该模型访问权限/账户未开通）。按约束**未反复重试**，仅保留一次调用的脱敏证据。

> **注意**：401 是 DashScope 服务端的真实拒绝，**不是**本地配置缺失（配置检查已 PASS、`real_external_configured=true`）。需用户核实密钥的有效性与 `qwen-plus` 的访问权限后重验。

## P4：业务验证 — 前端 Chat FAIL / Agent Trace PASS

### 前端 Chat（无头 Chrome 真实操作）

| 检查项 | 结果 |
|---|---|
| Chat 页面打开 | 正常 |
| 发送问题 | 成功提交（`退换货流程是怎样的`） |
| 前端显示模型生成内容 | **否** —— 显示 `出错了：[object Object]` |
| 检索来源显示 | 正常显示引用来源 `[1] p9_sample.txt` |
| 控制台 JS 错误 | 0 |

前端显示与 P3 的 LLM 401 一致：**检索链路正常，模型生成失败**。前端未出现前端自身故障，失败根因在 LLM 外部调用。

### Agent Trace（可观测性）

| 检查项 | 结果 |
|---|---|
| Trace 记录真实调用 | **是** —— `/admin` →「请求追踪」tab 存在真实 trace 记录（含 trace_id） |
| Trace 是否记录 LLM 调用与错误 | **是** —— trace 内记录了 LLM 调用、`rerank_status=fallback_lexical`、`degraded=true`、`重排降级：HTTPStatusError` 等真实降级信息 |

Trace 片段（脱敏，来自 `/api/chat` 返回）：

```json
{"embedding_profile":"local_hash:v1:1024","degraded":true,
 "warnings":["重排降级：HTTPStatusError"],
 "retrieval":{"dense_hits":1,"rerank_status":"fallback_lexical","degraded":true}}
```

> **区分**：本阶段中，**检索结果**来自真实 `local_hash` 检索（本地、非云端语义）；**Rerank 降级**因 Rerank 401 回退为 `fallback_lexical`（本地词法）；**LLM 输出**因 401 **完全未获得**。三者均未冒充真实模型输出。

## P5：保护约束核对

| 约束 | 执行情况 | 状态 |
|---|---|---|
| 不切换 Embedding Provider | `EMBEDDING_PROVIDER` 保持 `local_hash`，健康接口确认未切换 | **PASS** |
| 不触发全量重新索引 | 未执行任何重索引操作 | **PASS** |
| 不删除/重建 Milvus 集合 | 未操作；4 集合与 1024 维保持不变 | **PASS** |
| 不删除 SQLite/Milvus/上传/备份 | 数据卷 `rag-studio-data` 完整（`app.db`/`milvus.db` 均在） | **PASS** |
| 不修改代码 | 未改动任何源码 | **PASS** |
| 不执行压力/循环调用 | 仅发起 **1 次**最小真实调用，失败后未重试 | **PASS** |
| 密钥不读取/打印/提交 | 密钥仅写入 gitignore 的 `.env`；报告/日志/终端均脱敏 | **PASS** |

## 结论与后续

- **配置与后端健康均 PASS**，真实 DashScope LLM 调用链路**可达**（请求成功发至 DashScope）。
- **真实 LLM 调用 FAIL**：DashScope 返回 **401 Unauthorized**，未获得模型输出，前端 Chat 相应显示错误。
- **根因指向 API Key 认证失败**，非代码或配置缺失误判。需用户核实：
  1. `DASHSCOPE_API_KEY` 是否有效、未过期；
  2. 该账户是否已开通并授权 `qwen-plus`（百炼模型访问权限）；
  3. 账户余额/调用权限是否正常。
- 密钥核实并修正后，重启 backend（`docker compose up -d --force-recreate backend`），可重跑本阶段 P3/P4 验证。
- **本阶段不涉及** Embedding、Rerank、OCR、Judge 的真实验证结论。
