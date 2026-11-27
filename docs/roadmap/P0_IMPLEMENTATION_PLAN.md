# RAG Studio V2 P0 实施方案

- 文档版本：V2-DRAFT-1
- 状态：待项目负责人批准
- 编写日期：2026-11-27
- 基线：`d12357a5cc28d1e264bc3ba9f4b2e5134ce159d1`
- 实施状态：**NOT VERIFIED**
- 强制约束：本文件不允许被解释为已执行；未获批准不得修改业务代码

## 1. P0 目标

P0 不增加 RAG 业务功能，只消除会污染后续阶段的环境、安全、可复现和测试问题。

| 目标 | 状态 |
|---|---|
| 新环境可按文档恢复 | **NOT VERIFIED** |
| 配置缺省安全 | **NOT VERIFIED** |
| 启动脚本可移植 | **NOT VERIFIED** |
| 依赖可复现 | **NOT VERIFIED** |
| 测试可稳定运行 | **NOT VERIFIED** |
| 压测数据可安全清理 | **NOT VERIFIED** |
| API/SSE 测试入口建立 | **NOT VERIFIED** |
| 无默认弱口令 | **NOT VERIFIED** |
| 关键风险有回滚 | **NOT VERIFIED** |

## 2. P0 范围

### 2.1 包含

| 范围 | 状态 |
|---|---|
| 配置模板与校验 | **NOT VERIFIED** |
| Python 依赖锁定与 dev requirements | **NOT VERIFIED** |
| 前端依赖高危修复 | **NOT VERIFIED** |
| 可移植启动/停止脚本 | **NOT VERIFIED** |
| 测试临时目录与命令标准化 | **NOT VERIFIED** |
| 默认管理员安全初始化 | **NOT VERIFIED** |
| 压测清理脚本修复 | **NOT VERIFIED** |
| API/SSE 契约测试骨架 | **NOT VERIFIED** |
| 基础 CI 检查 | **NOT VERIFIED** |
| P0 验收报告 | **NOT VERIFIED** |

### 2.2 不包含

| 非范围 | 状态 | 原因 |
|---|---|---|
| 新检索/重排能力 | **BLOCKED** | P4/P5 |
| 新数据模型/租户 | **BLOCKED** | P1 |
| Agent/Graph | **BLOCKED** | P8/P9 |
| 替换 SQLite/Milvus | **BLOCKED** | 未批准 |
| 大规模重构 | **BLOCKED** | 非 P0 |
| 修改业务语义 | **BLOCKED** | P0 只修工程基线 |

## 3. 实施前置条件

| 条件 | 状态 | 说明 |
|---|---|---|
| 项目负责人批准 P0 | **BLOCKED** | 当前等待 |
| 确认可修改文件范围 | **NOT VERIFIED** | 需批准文件清单 |
| 确认管理员初始化策略 | **NOT VERIFIED** | 见 WP-05 |
| 确认是否升级前端依赖 | **NOT VERIFIED** | 见 WP-03 |
| 确认是否建立 CI | **NOT VERIFIED** | 见 WP-09 |
| 备份当前工作区 | **NOT VERIFIED** | 实施前执行 |
| 确认凭据是否提供 | **BLOCKED** | 不提供时真实冒烟记 BLOCKED |

## 4. 工作包

### WP-01 配置契约

| 项目 | 内容 |
|---|---|
| 目标 | 提供无密钥配置模板，明确所有必需变量 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `.env.example`、`docs/operations/CONFIGURATION.md`、`backend/app/core/config.py` |
| 约束 | 不写入真实 Key；不改变现有变量名，除非提供兼容 |
| 验收 | 模板可被复制；缺 JWT 时错误清晰；不含密钥 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-01-01 | 盘点配置变量 | **NOT VERIFIED** |
| P0-01-02 | 创建 `.env.example` | **NOT VERIFIED** |
| P0-01-03 | 配置说明与安全等级 | **NOT VERIFIED** |
| P0-01-04 | 缺失/非法配置错误测试 | **NOT VERIFIED** |

### WP-02 依赖锁定

| 项目 | 内容 |
|---|---|
| 目标 | 新环境安装结果可复现 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `backend/requirements.txt`、锁文件、`requirements-dev.txt`、CI |
| 约束 | 锁定本次已验证版本；升级另行评审 |
| 验收 | 两次全新安装版本一致；`pip check` 通过 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-02-01 | 记录已验证的 Python 版本 | **NOT VERIFIED** |
| P0-02-02 | 生成锁文件 | **NOT VERIFIED** |
| P0-02-03 | 拆分测试/压测依赖 | **NOT VERIFIED** |
| P0-02-04 | clean-env 安装验证 | **NOT VERIFIED** |

### WP-03 前端依赖安全

| 项目 | 内容 |
|---|---|
| 目标 | 修复或明确处置 3 个 high 漏洞 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `frontend/package.json`、`frontend/package-lock.json` |
| 约束 | 不改变业务 API/组件行为，先小版本升级并回归 |
| 验收 | `npm audit` 无可接受高危；`npm ci` + build 通过 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-03-01 | 确认漏洞修复版本 | **NOT VERIFIED** |
| P0-03-02 | 更新锁文件 | **NOT VERIFIED** |
| P0-03-03 | build/dev/页面回归 | **NOT VERIFIED** |
| P0-03-04 | audit 报告留证 | **NOT VERIFIED** |

### WP-04 可移植启动

| 项目 | 内容 |
|---|---|
| 目标 | 启动脚本不再依赖个人绝对路径 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `start.bat`、可选 `scripts/start.ps1`、README |
| 约束 | 支持自动发现 `.venv`；失败可读；不自动安装依赖 |
| 验收 | 新路径下可启动；不包含用户目录 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-04-01 | 脚本参数设计 | **NOT VERIFIED** |
| P0-04-02 | Python/Node 路径发现 | **NOT VERIFIED** |
| P0-04-03 | 启动失败提示 | **NOT VERIFIED** |
| P0-04-04 | Windows 冒烟 | **NOT VERIFIED** |

### WP-05 管理员安全初始化

| 项目 | 内容 |
|---|---|
| 目标 | 消除固定 `admin/123456` 生产风险 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `backend/app/core/config.py`、`database.py`、CLI、测试、文档 |
| 约束 | 不清空现有用户；不自动改已有密码；提供显式 rotate |
| 验收 | 空库首次初始化必须显式设置；已有库行为不破坏 |

推荐策略：

| 场景 | 行为 | 状态 |
|---|---|---|
| 空库 + `ADMIN_INITIAL_PASSWORD` | 创建管理员并记录一次性提示 | **NOT VERIFIED** |
| 空库 + 未设置 | 拒绝创建默认弱口令并给出说明 | **NOT VERIFIED** |
| 已有库 | 不自动改密 | **NOT VERIFIED** |
| 显式 rotate | 提供带确认的 CLI | **NOT VERIFIED** |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-05-01 | 初始化策略评审 | **NOT VERIFIED** |
| P0-05-02 | 实现安全 bootstrap | **NOT VERIFIED** |
| P0-05-03 | 实现 rotate CLI | **NOT VERIFIED** |
| P0-05-04 | 迁移/兼容测试 | **NOT VERIFIED** |

### WP-06 测试入口与临时目录

| 项目 | 内容 |
|---|---|
| 目标 | 测试在 Windows 临时目录受限时仍稳定 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `pyproject.toml`/`pytest.ini`、测试文档、CI |
| 约束 | 不掩盖真实测试失败；只设置隔离 basetemp |
| 验收 | 33+ 测试稳定通过；重复运行无残留冲突 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-06-01 | 固定测试命令 | **NOT VERIFIED** |
| P0-06-02 | 设置仓库内 basetemp | **NOT VERIFIED** |
| P0-06-03 | 增加清理/并发运行说明 | **NOT VERIFIED** |
| P0-06-04 | 两次重复测试 | **NOT VERIFIED** |

### WP-07 API/SSE 契约测试骨架

| 项目 | 内容 |
|---|---|
| 目标 | 在不调用真实模型的前提下固定 API/SSE 契约 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `backend/tests/api/`、`backend/tests/sse/`、测试 provider |
| 约束 | 明确 `EV-M`/`EV-S`；不得标为真实模型通过 |
| 验收 | 认证、错误、SSE 事件顺序、done/error、取消可测 |

SSE 契约至少覆盖：

| 事件/场景 | 状态 |
|---|---|
| `sources` | **NOT VERIFIED** |
| `delta` | **NOT VERIFIED** |
| `done` | **NOT VERIFIED** |
| `error` | **NOT VERIFIED** |
| 未知事件忽略 | **NOT VERIFIED** |
| 客户端断开 | **NOT VERIFIED** |
| 外部 provider 超时 | **NOT VERIFIED** |

### WP-08 压测清理修复

| 项目 | 内容 |
|---|---|
| 目标 | 清理脚本可移植、安全、正确 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `backend/loadtest/cleanup.py`、README |
| 约束 | 必须显式 `--db` 或从配置读取；默认 dry-run；错误 SQL 修复 |
| 验收 | 测试库清理正确；生产库无显式参数时拒绝 |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-08-01 | 修复硬编码路径 | **NOT VERIFIED** |
| P0-08-02 | 修复 SELECT/executemany 逻辑 | **NOT VERIFIED** |
| P0-08-03 | 增加 dry-run 与目标确认 | **NOT VERIFIED** |
| P0-08-04 | 测试库集成验证 | **NOT VERIFIED** |

### WP-09 基础 CI

| 项目 | 内容 |
|---|---|
| 目标 | 每次变更自动检查依赖、测试和构建 |
| 状态 | **NOT VERIFIED** |
| 预计文件 | `.github/workflows/ci.yml` 等 |
| 约束 | 不配置真实模型调用为 PR 必过项 |
| 验收 | backend tests、frontend ci/build、配置检查、secret scan |

任务：

| ID | 任务 | 状态 |
|---|---|---|
| P0-09-01 | CI 平台选择 | **NOT VERIFIED** |
| P0-09-02 | 后端测试 job | **NOT VERIFIED** |
| P0-09-03 | 前端 build job | **NOT VERIFIED** |
| P0-09-04 | secret/dependency scan | **NOT VERIFIED** |

### WP-10 真实模型冒烟（条件项）

| 项目 | 内容 |
|---|---|
| 目标 | 凭据获准时验证真实连通性与最小 RAG 流程 |
| 状态 | **BLOCKED** |
| 预计文件 | 不改业务；使用受控 smoke 脚本/环境变量 |
| 约束 | 不记录 Key；有预算；明确区域/模型 |
| 验收 | LLM/Embedding/Rerank 和一次真实问答有 `EV-R` 证据 |

若项目负责人不提供凭据：

- **BLOCKED**：P0 工程门禁可继续，但不得声称真实模型链路通过。
- **NOT VERIFIED**：真实 RAG 质量、成本和端到端效果。

## 5. 实施顺序

```text
0. 备份与批准
1. WP-01 配置契约
2. WP-02 Python 依赖锁定
3. WP-03 前端依赖安全
4. WP-04 可移植启动
5. WP-06 测试入口
6. WP-07 API/SSE 契约
7. WP-08 清理脚本
8. WP-05 管理员初始化
9. WP-09 CI
10. WP-10 真实冒烟（若凭据可用）
11. P0 验收报告与回滚演练
```

WP-01/02/03/04/06 可部分并行，但必须在统一分支和小批次提交中合并。

## 6. 预计文件变更清单

以下均为计划，不是实际变更：

| 文件/目录 | 变更类型 | 原因 | 状态 |
|---|---|---|---|
| `.env.example` | 新增 | 配置契约 | **NOT VERIFIED** |
| `docs/operations/CONFIGURATION.md` | 新增 | 配置说明 | **NOT VERIFIED** |
| `backend/requirements.txt` | 修改 | 固定版本 | **NOT VERIFIED** |
| `backend/requirements-dev.txt` | 新增 | 测试/压测依赖 | **NOT VERIFIED** |
| Python lock file | 新增 | 可复现 | **NOT VERIFIED** |
| `frontend/package.json` | 修改 | 安全升级 | **NOT VERIFIED** |
| `frontend/package-lock.json` | 修改 | 锁定修复 | **NOT VERIFIED** |
| `start.bat` | 修改 | 去掉硬编码 | **NOT VERIFIED** |
| `scripts/start.ps1` | 可选新增 | PowerShell 启动 | **NOT VERIFIED** |
| `pyproject.toml`/`pytest.ini` | 新增/修改 | 测试配置 | **NOT VERIFIED** |
| `backend/tests/api/` | 新增 | API 契约 | **NOT VERIFIED** |
| `backend/tests/sse/` | 新增 | SSE 契约 | **NOT VERIFIED** |
| `backend/app/core/config.py` | 修改 | 配置/管理员策略 | **NOT VERIFIED** |
| `backend/app/core/database.py` | 修改 | 安全 bootstrap | **NOT VERIFIED** |
| 管理员 rotate CLI | 新增 | 显式改密 | **NOT VERIFIED** |
| `backend/loadtest/cleanup.py` | 修改 | 安全清理 | **NOT VERIFIED** |
| `.github/workflows/ci.yml` | 新增 | CI | **NOT VERIFIED** |
| `reports/P0_ACCEPTANCE_REPORT.md` | 新增 | 阶段总结 | **NOT VERIFIED** |

## 7. 测试计划

| 测试 | 级别 | 状态 | 命令/方法 | 验收 |
|---|---|---|---|---|
| Python clean install | `EV-I` | **NOT VERIFIED** | fresh venv + lock | `pip check` |
| 后端单元 | `EV-M` | **NOT VERIFIED** | pytest | 全部通过 |
| API 认证/权限 | `EV-I` | **NOT VERIFIED** | TestClient | 状态码/错误码 |
| SSE 契约 | `EV-S` | **NOT VERIFIED** | stub provider | 事件顺序正确 |
| 管理员空库 bootstrap | `EV-I` | **NOT VERIFIED** | 临时 DB | 无默认弱口令 |
| 已有库兼容 | `EV-I` | **NOT VERIFIED** | 克隆临时 DB | 不清用户、不自动改密 |
| 清理脚本 dry-run | `EV-I` | **NOT VERIFIED** | 临时 DB | 默认不变更 |
| 清理脚本实际清理 | `EV-I` | **NOT VERIFIED** | 临时 DB | 会话/消息/账号正确 |
| 前端 clean install | `EV-I` | **NOT VERIFIED** | `npm ci` | 成功 |
| 前端 build | `EV-I` | **NOT VERIFIED** | `npm run build` | 成功 |
| 健康/代理 | `EV-I` | **NOT VERIFIED** | 启动两个服务 | 双 200 |
| 依赖审计 | `EV-I` | **NOT VERIFIED** | npm audit | 高危处置 |
| 真实 LLM | `EV-R` | **BLOCKED** | 真实 Key | 有明确响应 |
| 真实 Embedding | `EV-R` | **BLOCKED** | 真实 Key | 维度/向量 |
| 真实 Rerank | `EV-R` | **BLOCKED** | 真实 Key | 排序响应 |
| 真实 SSE | `EV-R` | **BLOCKED** | 真实模型 | sources/delta/done |

所有 `EV-S`/`EV-M` 测试通过均不得写成真实模型通过。

## 8. 验收条件

### 8.1 必须通过

| AC | 条件 | 状态 |
|---|---|---|
| AC-01 | 新环境按 README 安装成功 | **NOT VERIFIED** |
| AC-02 | Python 依赖可重复安装 | **NOT VERIFIED** |
| AC-03 | `pip check` 无损坏依赖 | **NOT VERIFIED** |
| AC-04 | 前端 `npm ci`/build 成功 | **NOT VERIFIED** |
| AC-05 | 后端测试稳定全部通过 | **NOT VERIFIED** |
| AC-06 | 前后端健康检查通过 | **NOT VERIFIED** |
| AC-07 | 启动脚本无个人绝对路径 | **NOT VERIFIED** |
| AC-08 | 空库无默认弱口令 | **NOT VERIFIED** |
| AC-09 | 已有库不被静默改密 | **NOT VERIFIED** |
| AC-10 | 清理脚本默认 dry-run 且目标安全 | **NOT VERIFIED** |
| AC-11 | SSE 契约测试可重复 | **NOT VERIFIED** |
| AC-12 | 前端高危依赖处置完成 | **NOT VERIFIED** |
| AC-13 | 无 Key/DB/日志进入 Git | **NOT VERIFIED** |
| AC-14 | 回滚演练成功 | **NOT VERIFIED** |

### 8.2 条件验收

| AC | 条件 | 状态 |
|---|---|---|
| AC-15 | 凭据提供时真实模型冒烟 | **BLOCKED** |
| AC-16 | 无凭据时明确记录 BLOCKED 且不阻断非模型 P0 | **BLOCKED** |

## 9. 证据要求

实施后必须提交 `reports/P0_ACCEPTANCE_REPORT.md`，包含：

| 内容 | 状态 |
|---|---|
| 实际提交哈希 | **NOT VERIFIED** |
| 文件变更清单 | **NOT VERIFIED** |
| 安装/测试/构建原始输出摘要 | **NOT VERIFIED** |
| 证据级别标签 | **NOT VERIFIED** |
| 安全审计 | **NOT VERIFIED** |
| 管理员初始化测试 | **NOT VERIFIED** |
| 清理脚本测试 | **NOT VERIFIED** |
| 回滚演练 | **NOT VERIFIED** |
| 未完成项 | **NOT VERIFIED** |
| 是否满足 AC-01..AC-16 | **NOT VERIFIED** |

## 10. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 依赖升级破坏构建 | **NOT VERIFIED** | 小版本、锁文件、构建回归 | 回退 package lock |
| 管理员策略破坏现有登录 | **NOT VERIFIED** | 已有库不自动改密 | 回退初始化逻辑 |
| 配置重命名破坏部署 | **NOT VERIFIED** | 兼容别名 | 回退配置代码 |
| 脚本改动无法启动 | **NOT VERIFIED** | 保留旧脚本/双路径 | 恢复旧脚本 |
| CI 误报阻塞 | **NOT VERIFIED** | 先观察后强制 | 暂停 gate |
| 清理脚本误删 | **NOT VERIFIED** | 默认 dry-run + 显式 DB | 从备份恢复 |
| 真实调用费用 | **BLOCKED** | 预算/最小样本 | 停止调用 |
| 测试临时目录权限 | **NOT VERIFIED** | 仓库内隔离 basetemp | 回到显式命令 |

## 11. 暂停与中止条件

| 条件 | 状态 | 处理 |
|---|---|---|
| 没有 P0 书面批准 | **BLOCKED** | 不开始 |
| 发现未备份数据 | **NOT VERIFIED** | 先备份 |
| 依赖升级涉及破坏性 API | **NOT VERIFIED** | 停止并重新评审 |
| 管理员策略要求批量改现有密码 | **NOT VERIFIED** | 不执行，等待批准 |
| 发现密钥进入 Git | **NOT VERIFIED** | 立即停止并清理（需单独授权） |
| 真实调用超预算 | **BLOCKED** | 中止 |
| 验收证据不足 | **NOT VERIFIED** | 不标记 PASS |

## 12. 批准清单

| 决策 | 默认建议 | 状态 |
|---|---|---|
| 批准 P0 实施 | 批准后按 WP 顺序执行 | **BLOCKED** |
| 管理员初始化方式 | 空库显式密码/一次性引导 | **NOT VERIFIED** |
| 是否升级前端依赖 | 修复 high 风险，需 build 回归 | **NOT VERIFIED** |
| 是否建立 CI | 建议建立最小 CI | **NOT VERIFIED** |
| 是否提供真实凭据 | 可选；不提供则 `EV-R` BLOCKED | **BLOCKED** |
| 真实调用预算 | 需明确上限 | **BLOCKED** |
| 文件变更授权范围 | 按第 6 节清单 | **NOT VERIFIED** |

## 13. P0 结论

**PASS**：P0 目标、工作包、文件清单、测试、验收、风险和回滚已完成设计。

**FAIL**：P0 代码与真实运行均未执行。

**BLOCKED**：项目负责人批准、真实凭据和预算尚未提供。

**NOT VERIFIED**：所有 P0 验收项均待实施后验证。

**STOP：等待项目负责人批准 P0 实施。**
