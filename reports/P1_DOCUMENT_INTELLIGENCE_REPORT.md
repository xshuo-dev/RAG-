# P1 阶段报告：Document Intelligence

- 日期：2026-11-27
- 分支：`feat/v2-p0-p10`
- 前置提交：P0 `2749aae`
- 真实模型：**BLOCKED**（本阶段解析能力不依赖模型）

## 1. 实施结果

| 能力 | 状态 | 证据 |
|---|---|---|
| TXT / Markdown 结构解析 | **PASS** | 标题、段落、Markdown 表格；单元测试 |
| PDF 文本与页码 | **PASS** | `pypdf`，页级 block，空页告警 |
| DOCX 标题、段落、表格 | **PASS** | `python-docx` 结构遍历 |
| HTML / HTM | **PASS** | 标准库解析器，提取标题/标题层级/段落/表格，忽略 script/style |
| 文件魔数与扩展名一致性 | **PASS** | PDF/DOCX magic 校验 |
| DOCX 压缩包安全 | **PASS** | 条目数、解压大小、压缩比限制 |
| 上传大小限制 | **PASS** | 配置化，HTTP 413 |
| 文件名净化 | **PASS** | basename、控制字符、非法字符、长度限制 |
| 质量评分与告警 | **PASS** | 字符量、替换符、控制字符；`low_content` / `ocr_required` |
| 无索引分析 API | **PASS** | `POST /api/documents/analyze` |
| 解析能力 API | **PASS** | `GET /api/documents/capabilities` |
| OCR | **BLOCKED** | 未安装 OCR 引擎/语言数据；接口明确返回不可用 |
| 版面分析 / 阅读顺序模型 | **FAIL** | 当前仅 PDF 文本抽取与基础结构 |
| 异步解析任务队列 | **FAIL** | 仍为同步上传处理；计划在 P2/P8 引入 |

## 2. 测试证据

| 命令 | 结果 |
|---|---|
| `python -m pytest -q` | **PASS**，53 passed |
| `python -m ruff check app tests` | **PASS** |
| `npm run lint` | **PASS** |
| `npm run build` | **PASS** |

关键测试：

- 纯文本质量与 SHA-256
- Markdown 标题/表格
- HTML title/heading/table 与 script 隔离
- DOCX 标题/表格
- PDF 页码元数据
- MIME 欺骗拒绝
- 二进制伪装文本拒绝
- 文件大小限制
- 文件名路径穿越净化
- API 无索引分析契约

证据级别：**EV-M**（解析逻辑）、**EV-I**（本机真实文件与 API），不含真实 OCR/模型调用。

## 3. 已知限制

| 限制 | 状态 | 影响 |
|---|---|---|
| 扫描 PDF 无 OCR | **BLOCKED** | 扫描件会被标记 `ocr_required`，不能发布到索引 |
| PDF 复杂表格/双栏顺序 | **FAIL** | 文本可能乱序；需 P2 版面增强 |
| 加密 PDF | **PASS（显式拒绝）** | 返回安全错误，不崩溃 |
| OCR 语言包 | **BLOCKED** | 需本地安装并审计许可证 |

## 4. 回滚

- 回滚点：P0 `2749aae`
- 新增解析器完全位于新模块，旧 `parse_content` 契约保留。
- 不回滚或删除已有上传、数据库和 Milvus 数据。
