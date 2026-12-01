# P12 Provider 真实调用 — 最终验收

- 时间：2026-11-30
- 分支：`fix/v2-provider-auth-validation`
- 状态：**PARTIAL**（代码与配置通过，真实调用 BLOCKED）

## 一、验收项逐项核对

| 验收标准 | 证据 | 结论 |
| --- | --- | --- |
| 配置读取正确 | `.env` 读取、容器注入、端点/模型核对 | PASS |
| Key 脱敏 | 全程仅记录长度，未输出内容；`.env` 不入 Git | PASS |
| LLM 真实调用 | DashScope 返回 401 invalid_api_key | **BLOCKED** |
| Rerank 真实调用 | DashScope 返回 401 InvalidApiKey | **BLOCKED** |
| Provider 错误分类 | 9 类错误精确区分，接口传递错误码 | PASS |
| 错误降级状态透明 | Agent 真实请求如实呈现 provider_auth，无伪造 | PASS |
| Embedding 迁移方案 | 方案完整、可回滚、禁止混用 | PASS |
| 不发生历史/新向量混用 | 未执行迁移，历史保持 local_hash | PASS |

## 二、代码与测试

- 修改文件：`provider_errors.py`、`llm.py`、`embedding.py`、`rerank.py`、`provider_gateway.py`。
- `ruff check app/services/`：**All checks passed!**
- 后端全量 `pytest`：**159 passed**（无回归）。
- 错误分类函数直接验证：9 类映射全部正确。

## 三、真实调用证据（脱敏）

- LLM：HTTP 401，`invalid_api_key`。
- Rerank：HTTP 401，`InvalidApiKey`。
- 接口探测：`state=FAIL`，`detail=HTTP 401，错误码 provider_auth`。
- Agent：`status=FAIL`，`answer=""`，`stop_reason=answer_provider_error`，无伪造。

## 四、根因与解除条件

- **根因**：`DASHSCOPE_API_KEY` 无效（外部凭据问题）。
- **解除**：在 DashScope 控制台获取有效 Key 并更新 `backend/.env`（步骤见 `P12_CREDENTIAL_AUDIT.md`），重启后端后重跑 `probe`。
- 代码侧已具备正确的错误识别与传递能力，凭据有效后即可真实调用，无需再改代码。

## 五、结论

P12 完成了凭据审计、错误分类重构、接口传递改进与 Embedding 迁移方案，代码与配置验证通过；真实 LLM / Rerank 调用因凭据无效 **BLOCKED**（外部条件，非代码缺陷）。整体 **PARTIAL**。
