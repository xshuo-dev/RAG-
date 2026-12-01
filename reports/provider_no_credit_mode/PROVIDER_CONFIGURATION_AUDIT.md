# Provider 配置审计（无充值模式）

- 审计日期：2026-12-01
- 项目目录：`E:\RAG-Studio`
- 分支：`fix/v2-provider-no-credit-mode`
- 基线提交：`072bb40`（P24）
- 审计范围：`backend/.env`（只读）、LLM / Embedding / Rerank / Judge / OCR Provider 工厂、Models 页面

> 本文不记录、不输出、不复制任何 API Key 内容。所有“是否配置”结论均为布尔判断。

## 1. 结论摘要

| 项目 | 结论 |
| --- | --- |
| 当前运行配置的 Provider / Key 匹配性 | **FAIL** |
| 代码层 Provider 凭据隔离 | **PASS** |
| 真实模型调用可用性 | **BLOCKED**（DeepSeek 账户额度耗尽，且当前 Key 被错误用于 DashScope） |
| 是否修改用户 `.env` | **否**（未覆盖任何 Key） |

## 2. 当前实际配置（脱敏）

证据：`evidence/provider_config_snapshot.txt`

| 配置项 | 实际值 |
| --- | --- |
| `LLM_PROVIDER` | `dashscope` |
| `LLM_MODEL` | `qwen-plus` |
| `LLM_BASE_URL` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `EMBEDDING_PROVIDER` | `local_hash` |
| `EMBEDDING_DIMENSION` | `1024` |
| `RERANK_PROVIDER` | `dashscope` |
| `DASHSCOPE_API_KEY` | 已配置（但实际为 DeepSeek Key，见下） |
| `DEEPSEEK_API_KEY` | 未配置 |
| `DASHSCOPE_LLM_BASE_URL` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `JUDGE_MODEL` | `qwen-plus` |
| `OCR_MODEL` | `qwen-vl-plus` |

## 3. 401 根因

用户已确认当前持有的是 **DeepSeek 官方 API Key**，DeepSeek 账户额度已耗尽；而 `.env` 中：

1. `LLM_PROVIDER=dashscope`；
2. `LLM_BASE_URL` 指向 DashScope 兼容端点；
3. Key 被写入 `DASHSCOPE_API_KEY`。

调用链为：

```text
stream_chat()
  -> resolve_llm_provider()
  -> LLM_PROVIDER=dashscope
  -> resolve_dashscope_provider()
  -> Authorization: Bearer <DASHSCOPE_API_KEY>
  -> POST https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
  -> HTTP 401
```

因此 401 表示 **Provider 与凭据不匹配**，不能据此判定“DeepSeek Key 无效”，更不能把余额不足标记为 Key 无效。

## 4. 代码审计与修复

### 4.1 LLM Provider Factory

- 新增 `LLMProviderConfig` 与 `resolve_llm_provider()`：
  - `dashscope` 只读取 `DASHSCOPE_API_KEY`；
  - `deepseek` 只读取 `DEEPSEEK_API_KEY`，Base URL 固定 `https://api.deepseek.com`；
  - DeepSeek 拒绝 `qwen*` / `text-embedding*` / `gte-*` 等 DashScope 模型名，避免把错误模型名发给 DeepSeek。
- `resolve_dashscope_provider()` 支持 `model_override` / `base_url_override`，供 Judge 固定使用 DashScope 与 `JUDGE_MODEL`。

### 4.2 Embedding / Rerank / OCR / Judge 的端点隔离

修复前，这些能力直接依赖 `LLM_BASE_URL` 或 `LLM_PROVIDER`：

- 一旦切换 `LLM_PROVIDER=deepseek` 并把 `LLM_BASE_URL` 改为 DeepSeek，Embedding / OCR / Judge 会把请求发往错误端点；
- 反过来，DashScope Key 也可能被错误用于 DeepSeek。

修复后：

- Embedding：固定使用 `DASHSCOPE_LLM_BASE_URL`；
- OCR：固定使用 `DASHSCOPE_LLM_BASE_URL` + `OCR_MODEL`；
- Judge：固定使用 `DASHSCOPE_LLM_BASE_URL` + `JUDGE_MODEL`；
- Rerank：继续使用 `DASHSCOPE_BASE_URL`（DashScope 原生 rerank 端点）。

### 4.3 Models 页面

- LLM 目录新增 `deepseek` Provider 与 `deepseek-chat` / `deepseek-reasoner`；
- OCR / Judge 的“当前模型”不再误用 `LLM_MODEL`，改为 `OCR_MODEL` / `JUDGE_MODEL`；
- 本地能力（`local_hash` / `lexical`）不再显示云端模型名；
- 新增 Rerank 熔断状态展示与“重置熔断”按钮。

## 5. 当前 Provider 状态（未发起任何外部调用）

| 类型 | Provider | 状态 | 说明 |
| --- | --- | --- | --- |
| LLM | dashscope | CONFIGURED | 凭据存在但实为 DeepSeek Key；真实调用预期 401 / 余额不足 |
| Embedding | local_hash | DEGRADED | 本地确定性哈希，可用，但不是云端语义模型 |
| Rerank | dashscope | CONFIGURED | 未真实验证；已知不可用时会熔断并降级 lexical |
| OCR | dashscope | CONFIGURED | 未真实验证 |
| Judge | dashscope | CONFIGURED | 未真实验证 |

## 6. 用户侧配置步骤（本阶段未执行）

在 `backend/.env` 中按以下方式修正（**不要**把 DeepSeek Key 留在 `DASHSCOPE_API_KEY`）：

```dotenv
# 真实 LLM：DeepSeek
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=<你的 DeepSeek Key>
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

# Embedding / Rerank / OCR / Judge 仍需要独立的 DashScope Key；
# 若暂时没有，请保持这些 Key 为空，相关能力会明确 BLOCKED / NOT VERIFIED。
DASHSCOPE_API_KEY=
```

DeepSeek 账户恢复额度前，即使配置正确，真实调用仍会返回 `QUOTA_EXHAUSTED`，属于外部阻塞，不得标记 PASS。

## 7. 最终判定

- 当前运行配置：**FAIL**（Provider 与 Key 不匹配，且额度耗尽）。
- 代码层隔离与错误分类：**PASS**。
- 真实 LLM 调用：**BLOCKED**（外部额度限制）。
- 本地降级能力：**PASS**（详见 `LOCAL_DEGRADED_MODE.md`）。
