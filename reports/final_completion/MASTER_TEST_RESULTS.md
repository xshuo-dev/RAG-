# MASTER — 测试结果汇总

日期：2026-12-01
环境：容器 `rag-dev`（Python 3.12）/ 宿主机 Node v24.15.0 npm 11.12.1

## 后端

| 项目 | 命令 | 结果 | 证据 |
| --- | --- | --- | --- |
| 全量测试 | `python -m pytest -q` | **PASS**（184 passed, 6 warnings） | `P24_FINAL_RELEASE/evidence/pytest_full.txt` |
| 静态检查 | `ruff check app tests` | **PASS**（All checks passed） | `P24_FINAL_RELEASE/evidence/ruff.txt` |
| 依赖漏洞 | `pip-audit -r requirements.txt` | **PASS**（无已知漏洞） | `P22_security/evidence/pip_audit_lock.txt` |
| 依赖漏洞（过滤平台包） | `pip-audit -r <filtered lock>` | **PASS** | P22 报告 |

新增测试（P19–P23）：
- `tests/test_retrieval_benchmark.py`（2）
- `tests/test_agent.py` 新增 3 项（token trace / extractive / refine）
- `tests/test_p22_security.py`（6：隔离/上传/JWT）
- `tests/test_p23_e2e.py`（1：全链路）

## 前端

| 项目 | 命令 | 结果 | 证据 |
| --- | --- | --- | --- |
| Lint | `npm run lint` | **PASS** | `P24_FINAL_RELEASE/evidence/frontend_lint.txt` |
| 单测 | `npm test` | **PASS**（2 files / 6 tests） | `P24_FINAL_RELEASE/evidence/frontend_test.txt` |
| 构建 | `npm run build` | **PASS**（仅 chunk 体积告警） | `P24_FINAL_RELEASE/evidence/frontend_build.txt` |
| Playwright 路由 | 11 路由未登录重定向 | **PASS**（11/11，0 console error） | `P24_FINAL_RELEASE/evidence/playwright_routes.json` |
| Playwright 截图 | 登录页 | **PASS** | `P24_FINAL_RELEASE/evidence/playwright_login.png` |

## 性能（隔离环境，真实测量）

见 `P22_security/evidence/p22_perf_result.json`：解析 643.7 chunks/s，
本地嵌入 2153.5 texts/s，dense/hybrid 均值 3.8/6.1ms，hybrid_rerank 153ms（降级含失败外部调用）。

## 检索基准（隔离环境）

见 `P19_retrieval/P19_RETRIEVAL_REPORT.md` 与 `evidence/p19_benchmark_result.json`：
5 策略 × 13 用例，HitRate@10=0.9167，hybrid NDCG@10=0.9064。

## 运行时

| 项目 | 结果 |
| --- | --- |
| 后端 `/api/health` | PASS（HTTP 200，含安全响应头） |
| `rag-studio-backend` | PASS（healthy） |
| `rag-studio-frontend` | PASS（healthy） |
| 前端 → 后端 | PASS（登录页显示“后端已连接”） |

## 未执行 / 阻塞

- `npm audit`：BLOCKED（镜像未实现安全端点）。
- Playwright 登录后 11 页逐页内容：NOT VERIFIED（本阶段无授权测试凭据；未重建运行镜像）。
- 真实 LLM/Embedding/Rerank/OCR/Judge 调用：BLOCKED（凭据 401）。
