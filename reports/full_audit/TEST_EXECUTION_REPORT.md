# RAG Studio V2 — 测试执行报告

- 执行时间：2026-11-30
- 执行环境：Windows，Python 3.12（`.venv`），Node v24.15.0 / npm 11.12.1
- 执行方式：在独立环境真实运行后端 pytest/ruff、前端 eslint/vitest/build
- 说明：测试使用隔离夹具（FakeClient / tmp_path），不触碰真实 SQLite/Milvus 数据

## 一、后端测试

### 1. pytest

| 项 | 值 |
|---|---|
| 命令 | `python -m pytest -q --basetemp=.pytest_runtime` |
| 环境变量 | `APP_ENV=test`、`JWT_SECRET=test-only-...` |
| 工作目录 | `backend/` |
| 结果 | **107 passed, 11 warnings, 0 failed, 0 skipped** |
| 耗时 | ~19s |
| 结论 | **PASS** |

覆盖 18 个测试文件：test_auth、test_agent、test_api_contract、test_bootstrap、test_cleanup、test_config、test_document_intelligence、test_document_service、test_evaluation、test_graph_rag、test_loader、test_observability、test_p8_security、test_rag_service、test_rate_limit、test_retrieval、test_security 等。

> 备注：测试过程中 milvus-lite 关闭时出现一条日志 `I/O operation on closed file`（server_manager 释放日志），属第三方库清理告警，不影响断言结果，全部用例通过。

### 2. ruff（静态检查）

| 范围 | 命令 | 结果 | 结论 |
|---|---|---|---|
| app/ | `ruff check app` | All checks passed! | PASS |
| tests/ | `ruff check tests` | All checks passed! | PASS |
| loadtest/ | `ruff check loadtest` | **11 errors**（UP009 编码声明、F401 未用导入） | **FAIL** |
| 全量 | `ruff check .` | Found 11 errors | **FAIL** |

- `app/` 与 `tests/` 代码规范干净。
- **`loadtest/`（压测脚本）存在 11 个可自动修复的 lint 错误**（多为 `# -*- coding: utf-8 -*-` 冗余声明、`random`/`subprocess` 未使用导入）。因 ruff 配置未排除 `loadtest/`，全量检查不通过。**FAIL（压测脚本目录）**。

## 二、前端测试

### 1. eslint

| 项 | 值 |
|---|---|
| 命令 | `npx eslint .` |
| 结果 | 通过（exit 0，无输出） |
| 结论 | **PASS** |

### 2. vitest（单元测试）

| 项 | 值 |
|---|---|
| 命令 | `npx vitest run` |
| 结果 | **Test Files 1 passed，Tests 2 passed** |
| 结论 | **PASS** |

### 3. 生产构建

| 项 | 值 |
|---|---|
| 命令 | `npx vite build` |
| 结果 | ✓ built in 1.05s，成功 |
| 警告 | chunk > 500kB（index 主包 1015 kB / gzip 327 kB） |
| 结论 | **PASS（构建成功）**；chunk 体积为优化建议，非失败 |

## 三、测试覆盖评估

| 层 | 覆盖 | 结论 |
|---|---|---|
| 后端单元/集成测试 | 107 用例，覆盖认证/检索/Agent/文档/评估/Graph/观测/安全/限流 | PASS |
| 后端静态检查（核心） | app/ + tests/ 干净 | PASS |
| 后端静态检查（压测脚本） | loadtest/ 11 错误 | FAIL |
| 前端静态检查 | eslint 通过 | PASS |
| 前端单元测试 | 2 用例通过 | PASS（覆盖较薄，仅 text.js） |
| 前端生产构建 | 构建成功 | PASS |

## 四、结论

- **后端核心代码测试与规范：PASS**（pytest 107 全绿，app/tests ruff 干净）。
- **压测脚本规范：FAIL**（loadtest/ 11 个 ruff 错误，建议 `ruff check --fix` 或在配置中明确其范围）。
- **前端测试与构建：PASS**（eslint/vitest/build 均通过）。
- 测试体系整体可运行、可回归，主要短板是**前端单测覆盖较薄**、**压测脚本未纳入 lint 规范**。
