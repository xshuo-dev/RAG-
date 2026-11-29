# RAG Studio V2 文档智能与知识处理

- 文档版本：V2-DRAFT-1
- 覆盖阶段：P2 Document Intelligence、P3 Knowledge Processing 与索引生命周期
- 状态：设计完成，未实施
- 实施状态：**NOT VERIFIED**
- 当前约束：不得修改业务代码，等待 P0 批准和后续阶段授权

## 1. 阶段目标

| 目标 | 状态 | 验收方向 |
|---|---|---|
| 多格式可靠解析 | **NOT VERIFIED** | TXT/MD/PDF/DOCX/HTML/OCR 各有契约和样本集 |
| 版面和表格可追溯 | **NOT VERIFIED** | 页码、章节、表格、坐标和文本偏移可回溯 |
| 知识版本化 | **NOT VERIFIED** | 文档版本不可变，发布/回滚可审计 |
| 入库原子化 | **NOT VERIFIED** | 失败版本不进入可检索集合 |
| 处理可恢复 | **NOT VERIFIED** | 幂等重试、死信、人工重入 |
| 权限与敏感信息治理 | **NOT VERIFIED** | 解析产物携带 ACL，敏感数据可标记/隔离 |

## 2. 现状分析

| 能力 | 现状 | 状态 | 证据 |
|---|---|---|---|
| TXT/Markdown | UTF-8/GBK 读取 | **PASS** | `EV-I` 单元测试 |
| PDF | pypdf 文本抽取 | **PARTIAL** | 空 PDF 冒烟，真实 PDF 未系统验证 |
| DOCX | 段落 + 表格单元格文本 | **PASS** | `EV-I` 冒烟 |
| 切分 | 500 字、50 overlap、中文分隔符 | **PASS** | `EV-M` 单元测试 |
| 文件校验 | 仅扩展名 | **FAIL** | 未验证 MIME/magic |
| OCR | 无 | **FAIL** | 无代码 |
| 版面/表格语义 | 无 | **FAIL** | 文本级拼接 |
| 文档版本 | 无 | **FAIL** | 更新只能新增/删除 |
| 块级血缘 | 只有 `doc_id + text` | **FAIL** | 无页码、偏移、章节 |
| 入库任务状态 | `ready/failed` | **PARTIAL** | 同步处理，无队列状态机 |
| 原子发布 | 无 | **FAIL** | 处理中可能已有部分向量 |
| 敏感信息 | 无 | **FAIL** | 无检测/脱敏 |

关键现有文件：

- `backend/app/services/loader.py`
- `backend/app/services/document_service.py`
- `backend/app/core/milvus.py`
- `backend/app/api/documents.py`
- `backend/app/models/document.py`

## 3. 目标架构

```mermaid
flowchart LR
    UP[Upload Gateway] --> OBJ[(Quarantine Object Store)]
    UP --> PG[(Document/Version DB)]
    UP --> Q[Ingestion Queue]
    Q --> V[Validate]
    V --> R[Parser Router]
    R --> TXT[Text/Markdown]
    R --> PDF[PDF/Layout]
    R --> OFF[Office]
    R --> OCR[OCR]
    TXT --> N[Normalizer]
    PDF --> N
    OFF --> N
    OCR --> N
    N --> CH[Chunker]
    CH --> EN[Enrichment]
    EN --> EMB[Embedding]
    EMB --> IDX[Index Publisher]
    IDX --> VDB[(Vector Store)]
    IDX --> GDB[(Graph Store)]
    IDX --> MAN[(Index Manifest)]
    IDX --> PUB[Published Version]
```

### 3.1 核心边界

| 边界 | 职责 | 状态 |
|---|---|---|
| Upload Gateway | 配额、MIME/magic、病毒扫描、流式存储、任务创建 | **NOT VERIFIED** |
| Parser Router | 按内容类型和策略选择解析器 | **NOT VERIFIED** |
| Document Intelligence | 解析、版面、表格、OCR、规范化 | **NOT VERIFIED** |
| Knowledge Processing | 切分、元数据、实体、质量规则 | **NOT VERIFIED** |
| Index Publisher | Embedding、向量/图谱写入、manifest、发布 | **NOT VERIFIED** |
| Lifecycle Manager | 更新、删除、重建、回滚、归档 | **NOT VERIFIED** |

## 4. 解析契约

### 4.1 解析结果

```json
{
  "schema_version": "1.0",
  "document_version_id": "dv_01",
  "parser": {"name": "pdf-layout", "version": "x.y.z"},
  "language": ["zh", "en"],
  "page_count": 12,
  "blocks": [
    {
      "block_id": "b_1",
      "type": "table",
      "page": 3,
      "bbox": [72, 120, 520, 310],
      "section_path": ["售后政策", "退货条件"],
      "text": "...",
      "table": {"headers": [], "rows": []},
      "confidence": 0.96
    }
  ],
  "warnings": [],
  "errors": []
}
```

### 4.2 Chunk 契约

| 字段 | 必填 | 状态 | 说明 |
|---|---|---|---|
| `chunk_id` | 是 | **NOT VERIFIED** | 稳定、可重建 |
| `document_version_id` | 是 | **NOT VERIFIED** | 不可变版本 |
| `workspace_id` / `kb_id` | 是 | **NOT VERIFIED** | 租户与知识域 |
| `text` | 是 | **NOT VERIFIED** | 原文内容 |
| `text_hash` | 是 | **NOT VERIFIED** | 去重和校验 |
| `page_from/page_to` | 是 | **NOT VERIFIED** | 引用定位 |
| `char_start/char_end` | 是 | **NOT VERIFIED** | 原文偏移 |
| `section_path` | 是 | **NOT VERIFIED** | 章节层级 |
| `block_type` | 是 | **NOT VERIFIED** | 段落/表格/图注等 |
| `token_count` | 是 | **NOT VERIFIED** | 上下文预算 |
| `acl` | 是 | **NOT VERIFIED** | 权限过滤 |
| `parser_version` | 是 | **NOT VERIFIED** | 可重现 |
| `chunker_version` | 是 | **NOT VERIFIED** | 可回滚 |

## 5. 处理状态机

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> validating
    validating --> rejected: 类型/配额/安全失败
    validating --> parsing
    parsing --> normalizing
    normalizing --> chunking
    chunking --> enriching
    enriching --> embedding
    embedding --> indexing
    indexing --> published
    parsing --> failed
    normalizing --> failed
    chunking --> failed
    enriching --> failed
    embedding --> failed
    indexing --> failed
    failed --> retrying
    retrying --> validating
    failed --> dead_letter
    published --> superseded
    published --> deleting
    deleting --> deleted
```

| 状态 | 可见性 | 状态 |
|---|---|---|
| `queued/validating/parsing/...` | 管理端可见 | **NOT VERIFIED** |
| `published` | 允许检索 | **NOT VERIFIED** |
| `failed/dead_letter` | 禁止检索 | **NOT VERIFIED** |
| `superseded` | 保留回滚窗口 | **NOT VERIFIED** |
| `deleted` | 不再检索 | **NOT VERIFIED** |

## 6. 错误分类

| 错误码 | 类型 | 可重试 | 状态 |
|---|---|---|---|
| `DOC_UNSUPPORTED_TYPE` | 输入 | 否 | **NOT VERIFIED** |
| `DOC_TOO_LARGE` | 配额 | 否 | **NOT VERIFIED** |
| `DOC_MALWARE` | 安全 | 否 | **NOT VERIFIED** |
| `DOC_PARSE_FAILED` | 解析 | 视原因 | **NOT VERIFIED** |
| `DOC_OCR_LOW_CONFIDENCE` | 质量 | 人工 | **NOT VERIFIED** |
| `DOC_EMBED_RATE_LIMIT` | 外部依赖 | 是 | **NOT VERIFIED** |
| `DOC_EMBED_TIMEOUT` | 外部依赖 | 是 | **NOT VERIFIED** |
| `DOC_INDEX_FAILED` | 索引 | 是 | **NOT VERIFIED** |
| `DOC_PUBLISH_CONFLICT` | 并发 | 是 | **NOT VERIFIED** |
| `DOC_DELETE_PARTIAL` | 一致性 | 是 | **NOT VERIFIED** |

## 7. P2 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P2-01 | 定义解析器与解析结果 schema | P1 数据模型 | **NOT VERIFIED** |
| P2-02 | 实现 MIME/magic 与上传配额校验 | P0 | **NOT VERIFIED** |
| P2-03 | 增加隔离对象存储与安全扫描接口 | P1 | **NOT VERIFIED** |
| P2-04 | 实现 PDF 页码、文本块和表格候选 | P2-01 | **NOT VERIFIED** |
| P2-05 | 实现 DOCX 标题/段落/表格结构 | P2-01 | **NOT VERIFIED** |
| P2-06 | 接入 OCR Adapter 与置信度 | P2-01 | **NOT VERIFIED** |
| P2-07 | 规范化、去页眉页脚、乱码处理 | P2-04/05 | **NOT VERIFIED** |
| P2-08 | 解析质量指标与样本集 | P2-04/05/06 | **NOT VERIFIED** |
| P2-09 | 上传异步化和任务状态 API | P1 | **NOT VERIFIED** |
| P2-10 | 敏感信息标记/隔离策略 | P1 安全 | **NOT VERIFIED** |

## 8. P3 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P3-01 | 文档/版本/块/ACL 数据模型 | P1 | **NOT VERIFIED** |
| P3-02 | 幂等切分和稳定 chunk ID | P3-01 | **NOT VERIFIED** |
| P3-03 | 元数据与实体富化 | P3-01 | **NOT VERIFIED** |
| P3-04 | Embedding profile 与批处理 | P0/P3-01 | **NOT VERIFIED** |
| P3-05 | 向量/图谱写入与 index manifest | P3-01 | **NOT VERIFIED** |
| P3-06 | 原子发布与回滚 | P3-05 | **NOT VERIFIED** |
| P3-07 | 删除/更新补偿任务 | P3-05 | **NOT VERIFIED** |
| P3-08 | 索引重建工具与进度 | P3-05 | **NOT VERIFIED** |
| P3-09 | 任务重试、死信、管理端操作 | P2-09 | **NOT VERIFIED** |
| P3-10 | 知识与索引质量门禁 | P3-08 | **NOT VERIFIED** |

## 9. 预计文件变更清单

仅为设计预估，当前不存在已实施变更。

| 区域 | 预计文件/目录 | 状态 |
|---|---|---|
| 解析器 | `backend/app/document_intelligence/` | **NOT VERIFIED** |
| 知识处理 | `backend/app/knowledge/` | **NOT VERIFIED** |
| 任务与 worker | `backend/app/workers/ingestion/` | **NOT VERIFIED** |
| 数据模型 | `backend/app/models/`、migrations | **NOT VERIFIED** |
| API | `backend/app/api/v1/documents.py` 等 | **NOT VERIFIED** |
| 测试样本 | `backend/tests/fixtures/documents/` | **NOT VERIFIED** |
| 测试 | 解析、状态机、幂等、发布、回滚 | **NOT VERIFIED** |

## 10. 测试计划

| 测试 | 证据级别 | 状态 | 验收 |
|---|---|---|---|
| 解析器单元测试 | `EV-M` | **NOT VERIFIED** | 每种格式边界与错误 |
| 真实文件解析回归 | `EV-I` | **NOT VERIFIED** | 固定样本集逐版本对比 |
| OCR/PDF/DOCX 真实样本 | `EV-I` | **NOT VERIFIED** | 文本/表格/页码质量阈值 |
| 任务状态机 | `EV-M` | **NOT VERIFIED** | 不允许非法跳过发布 |
| 队列与重试集成 | `EV-I` | **NOT VERIFIED** | 超时/429/部分失败可恢复 |
| Embedding 真实调用 | `EV-R` | **BLOCKED** | 凭据与预算批准 |
| 原子发布/回滚 | `EV-I` | **NOT VERIFIED** | 失败版本不可检索，回滚可用 |
| 删除一致性 | `EV-I` | **NOT VERIFIED** | 原文/向量/图谱/缓存一致 |
| 安全上传 | `EV-I` | **NOT VERIFIED** | 伪装类型、超大文件、压缩炸弹拒绝 |
| 权限过滤 | `EV-I` | **NOT VERIFIED** | 跨 workspace 0 泄漏 |

## 11. 验收条件

| 条件 | 状态 | 门禁 |
|---|---|---|
| 解析质量样本集覆盖率 | **NOT VERIFIED** | 所有承诺格式均有样本与阈值 |
| 失败版本隔离 | **NOT VERIFIED** | 未发布版本不可被问答检索 |
| 版本回滚 | **NOT VERIFIED** | 可回退到上一已发布版本 |
| 幂等重试 | **NOT VERIFIED** | 重复任务不重复产生 chunk/向量 |
| 删除一致性 | **NOT VERIFIED** | 全资产清理或明确隔离 |
| 权限继承 | **NOT VERIFIED** | 每块携带 ACL，检索强制过滤 |
| 观测性 | **NOT VERIFIED** | 任务状态、耗时、失败分类、重试次数可见 |
| 真实 Embedding | **BLOCKED** | 没有凭证不得宣称入库链路通过 |

## 12. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 解析器升级改变切分 | **NOT VERIFIED** | parser/chunker 版本化 | 回退版本并重建索引 |
| 向量写入部分成功 | **NOT VERIFIED** | 原子 manifest/发布指针 | 切换到旧 manifest |
| 删除失败留下向量 | **NOT VERIFIED** | 删除意图 + 补偿任务 | 可重放删除任务 |
| OCR 质量低 | **NOT VERIFIED** | 置信度阈值和人工复核 | 禁用特定 OCR 版本 |
| 文档含敏感信息 | **NOT VERIFIED** | 检测/隔离/审计 | 下线版本并清理缓存 |
| 队列积压 | **NOT VERIFIED** | 并发、背压、优先级 | 暂停上传，保留任务 |

## 13. 结论

**PASS**：文档智能与知识处理的边界、数据契约、任务拆分、测试和验收门禁已完成设计。

**FAIL**：当前实现只支持基础解析与同步入库，不满足 P2/P3 目标。

**BLOCKED**：真实 Embedding 与真实文档入库端到端验证缺少外部凭据。

**NOT VERIFIED**：所有 P2/P3 任务均未开始，不得将本文档视为实现完成。
