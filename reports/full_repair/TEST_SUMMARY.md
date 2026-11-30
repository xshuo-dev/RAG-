# 测试与质量汇总报告

- 状态：**PASS**
- 分支：`feat/v2-full-product-repair`

## 后端测试

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 单元/集成测试 | `pytest -q`（APP_ENV=test） | **153 passed** |
| 代码规范 | `python -m ruff check .` | **All checks passed**（含 loadtest） |

覆盖：认证、知识库、分块、文档处理、评估数据集/任务/状态机、模型/配置/备份、检索、问答、Agent、观测、安全、限流、备份恢复、Schema 契约等。

> 说明：pytest 结束时出现 `I/O operation on closed file` 日志噪音，为 Milvus-Lite 关闭连接的已知无害提示，测试本身全部通过。

## 前端测试

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 代码规范 | `npx eslint src` | **0 error**（0 可自动修复警告） |
| 单元测试 | `npx vitest run` | **6 passed** |
| 生产构建 | `npx vite build` | **PASS** |

覆盖：API Client（Chat SSE）、组件/页面测试等。

## 新增 / 修复测试

- `tests/test_kb_chunk_api.py`：新增删除空知识库回归测试，测试引擎对齐生产启用 `PRAGMA foreign_keys=ON`。
- `tests/test_retrieval.py`：新增 Rerank DashScope 401 异常归一回归测试。

## 浏览器测试

- Playwright 真实浏览器逐页验收，11 页全部通过，0 控制台/接口错误，截图 12 张。

## 测试数量汇总

- 后端 pytest：153 项通过。
- 前端 Vitest：6 项通过。
- 前端 ESLint：0 error。
- 后端 Ruff：0 error。
- 浏览器 UI 验收：11 页通过。

## 结论

后端与前端测试全部通过，新增回归测试覆盖联调中发现的缺陷。**PASS**。
