# RAG Studio V2 检索引擎

- 文档版本：V2-DRAFT-1
- 覆盖阶段：P4 Hybrid Retrieval、P5 Rerank 与引用
- 状态：设计完成，未实施
- 实施状态：**NOT VERIFIED**
- 当前约束：P4/P5 不得在获得阶段授权前开发

## 1. 阶段目标

| 目标 | 状态 | 验收方向 |
|---|---|---|
| 可配置混合检索 | **NOT VERIFIED** | 稠密 + 稀疏 + 图谱候选可组合 |
| 权限下推 | **NOT VERIFIED** | workspace/KB/ACL 在查询层强制 |
| 查询理解 | **NOT VERIFIED** | 改写、分解、意图与过滤条件 |
| 可靠重排 | **NOT VERIFIED** | 主备模型、批量、超时、熔断 |
| 可追溯上下文 | **NOT VERIFIED** | 引用可定位到 chunk/version/page |
| 可评测 | **NOT VERIFIED** | Recall/NDCG/引用指标形成门禁 |
| 可降级 | **NOT VERIFIED** | 单路检索/重排失败时显式降级 |

## 2. 现状分析

| 能力 | 现状 | 状态 | 证据 |
|---|---|---|---|
| 稠密检索 | 1024 维 COSINE | **PASS** | `EV-I` Milvus 冒烟 |
| 稀疏检索 | jieba + BM25 | **PASS** | `EV-I` Milvus 冒烟 |
| 融合 | 固定 `RRFRanker(60)` | **PARTIAL** | 机制可用，不可配置 |
| Rerank | 百炼 `gte-rerank-v2` | **BLOCKED** | 无凭据，未真实调用 |
| 召回数量 | 固定 8 / 4 | **PARTIAL** | 硬编码 |
| 查询改写 | 无 | **FAIL** | 原文直接检索 |
| 元数据过滤 | 无 | **FAIL** | 无 KB/ACL/时间过滤 |
| 多租户 | 无 | **FAIL** | 全局知识库 |
| 去重 | 前 50 字相同 | **PARTIAL** | 无多样性控制 |
| 引用 | `doc_id + text + score` | **PARTIAL** | 无 chunk/page/version |
| 缓存 | 全局语义缓存，阈值 0.92 | **FAIL** | 无权限/版本/TTL 隔离 |
| 失败降级 | 无 | **FAIL** | 外部失败直接中断 |
| 检索评测 | 8 条问题 HitRate/MRR | **PARTIAL** | 数据量小、无答案/引用 |

关键现有文件：

- `backend/app/core/milvus.py`
- `backend/app/services/embedding.py`
- `backend/app/services/rerank.py`
- `backend/app/services/rag_service.py`
- `backend/app/api/chat.py`

## 3. 目标查询架构

```mermaid
flowchart TB
    Q[User Query] --> AUTH[Authorize & Tenant Context]
    AUTH --> NORM[Normalize]
    NORM --> UNDERSTAND[Intent / Rewrite / Decompose]
    UNDERSTAND --> FILTER[Compile ACL & Metadata Filters]
    FILTER --> DENSE[Dense Retrieval]
    FILTER --> SPARSE[Sparse Retrieval]
    FILTER --> GRAPH[Graph Retrieval]
    DENSE --> FUSE[Candidate Fusion]
    SPARSE --> FUSE
    GRAPH --> FUSE
    FUSE --> DEDUP[Dedup / Diversity]
    DEDUP --> RERANK[Rerank Gateway]
    RERANK --> CTX[Context Builder]
    CTX --> CITE[Citation Validator]
    CITE --> OUT[Evidence Package]
```

### 3.1 检索阶段

| 阶段 | 职责 | 状态 |
|---|---|---|
| Authorize | 从身份上下文注入 workspace，不做客户端信任 | **NOT VERIFIED** |
| Normalize | Unicode、空白、语言、同义词基础处理 | **NOT VERIFIED** |
| Understand | 意图、过滤条件、改写/分解 | **NOT VERIFIED** |
| Filter | 编译 ACL、KB、文档、时间、标签条件 | **NOT VERIFIED** |
| Retrieve | Dense/BM25/Graph 并行或受控执行 | **NOT VERIFIED** |
| Fuse | RRF/加权融合，保留每路名次 | **NOT VERIFIED** |
| Rerank | 精排并记录前后名次 | **NOT VERIFIED** |
| Build Context | token 预算、多样性、稳定引用编号 | **NOT VERIFIED** |

## 4. 检索契约

### 4.1 请求

```json
{
  "query": "这款耳机的续航时间？",
  "workspace_id": "from-auth-context",
  "knowledge_base_ids": ["kb_product"],
  "filters": {
    "document_ids": [],
    "tags": ["售后"],
    "published_after": "2026-01-01"
  },
  "retrieval": {
    "dense": true,
    "sparse": true,
    "graph": false,
    "top_k": 20
  },
  "rerank": {"enabled": true, "top_n": 6},
  "trace": {"request_id": "req_01"}
}
```

### 4.2 候选

| 字段 | 状态 | 说明 |
|---|---|---|
| `chunk_id` | **NOT VERIFIED** | 稳定块 ID |
| `document_version_id` | **NOT VERIFIED** | 版本可追溯 |
| `workspace_id/kb_id` | **NOT VERIFIED** | 隔离 |
| `text/text_hash` | **NOT VERIFIED** | 原文与校验 |
| `page_from/page_to/section_path` | **NOT VERIFIED** | 引用定位 |
| `score_dense/score_sparse/score_fused` | **NOT VERIFIED** | 分阶段分数 |
| `score_rerank` | **NOT VERIFIED** | 重排分 |
| `rank_before/rank_after` | **NOT VERIFIED** | 可解释变化 |
| `acl` | **NOT VERIFIED** | 权限证据 |
| `retrieval_sources` | **NOT VERIFIED** | dense/sparse/graph 来源 |
| `trace_id` | **NOT VERIFIED** | 可观测关联 |

当前实现：**FAIL**。只有 `text/doc_id/score`，不足支撑引用、权限和回归分析。

## 5. Hybrid Retrieval 设计

| 策略 | 目标 | 状态 |
|---|---|---|
| Dense | 多 embedding profile，索引版本化 | **NOT VERIFIED** |
| Sparse | BM25/分析器/同义词可配置 | **NOT VERIFIED** |
| Fusion | RRF 或加权融合，记录权重版本 | **NOT VERIFIED** |
| Filter | 查询前过滤，避免先召回后丢弃 | **NOT VERIFIED** |
| Parallelism | 各路超时与取消 | **NOT VERIFIED** |
| Diversity | MMR/聚类去冗余 | **NOT VERIFIED** |
| Degradation | 单路失败时返回显式降级标记 | **NOT VERIFIED** |
| Cache Key | workspace/kb/index/acl/query 版本 | **NOT VERIFIED** |

## 6. Query Understanding 设计

| 能力 | 目标 | 状态 |
|---|---|---|
| 意图分类 | 直接回答/知识检索/图/工具/澄清 | **NOT VERIFIED** |
| 查询改写 | 保留原查询，记录改写模型与版本 | **NOT VERIFIED** |
| 子查询分解 | 复杂问题拆分并记录依赖 | **NOT VERIFIED** |
| 过滤条件提取 | 时间、产品、标签、文档范围 | **NOT VERIFIED** |
| 语言处理 | 中英文、混合语言 | **NOT VERIFIED** |
| 安全过滤 | 注入模式、越权过滤条件拒绝 | **NOT VERIFIED** |

## 7. Rerank 设计

```mermaid
flowchart LR
    C[Candidates] --> B[Batch Planner]
    B --> P[Primary Provider]
    P -->|success| S[Score Merge]
    P -->|timeout/429/error| F[Fallback]
    F --> S
    S --> O[Ranked Evidence]
    P -. metrics .-> OBS[Observability]
    F -. metrics .-> OBS
```

| 组件 | 要求 | 状态 |
|---|---|---|
| 主供应商 | 可配置模型、超时、重试上限 | **NOT VERIFIED** |
| 备用策略 | 次级模型或融合分排序 | **NOT VERIFIED** |
| 批量 | 按 token、条数、超时分批 | **NOT VERIFIED** |
| 质量 | NDCG/MRR/人工相关性 | **NOT VERIFIED** |
| 成本 | 记录输入 token、调用次数、延迟 | **NOT VERIFIED** |
| 版本 | 模型/配置/Prompt 版本化 | **NOT VERIFIED** |
| 数据保护 | 不向未批准供应商发送敏感内容 | **NOT VERIFIED** |

## 8. Context Builder 与引用

| 规则 | 状态 | 说明 |
|---|---|---|
| token 预算 | **NOT VERIFIED** | 按模型上下文和预留输出计算 |
| 来源多样性 | **NOT VERIFIED** | 避免单一文档占满上下文 |
| 稳定编号 | **NOT VERIFIED** | 同一证据在同一回答中编号稳定 |
| 原样引用 | **NOT VERIFIED** | 引用文本与存储 chunk 可校验 |
| 覆盖检查 | **NOT VERIFIED** | 关键陈述必须关联证据 |
| 引用透明度 | **NOT VERIFIED** | 前端可展开到页码/章节/片段 |
| 缺失标注 | **NOT VERIFIED** | 无证据时明确拒绝或标注 |

## 9. 语义缓存设计

| 要求 | 状态 | 说明 |
|---|---|---|
| 租户隔离 | **NOT VERIFIED** | cache key 含 workspace/kb |
| ACL 隔离 | **NOT VERIFIED** | ACL 版本参与 key |
| 索引版本 | **NOT VERIFIED** | 文档更新后失效 |
| TTL | **NOT VERIFIED** | 明确过期策略 |
| 命中解释 | **NOT VERIFIED** | 记录相似度、来源、版本 |
| 污染清理 | **NOT VERIFIED** | 删除/回滚时可清理 |
| 质量门禁 | **NOT VERIFIED** | 缓存答案仍需引用策略 |

当前实现：**FAIL**。全局缓存无租户、版本、ACL 和 TTL。

## 10. P4 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P4-01 | 定义检索请求/候选/证据 schema | P1/P3 | **NOT VERIFIED** |
| P4-02 | 实现 ACL/元数据过滤编译 | P1 | **NOT VERIFIED** |
| P4-03 | Dense/Sparse Provider 接口 | P3 | **NOT VERIFIED** |
| P4-04 | 可配置 RRF/加权融合 | P4-03 | **NOT VERIFIED** |
| P4-05 | Query normalization/rewrite/decompose | P4-01 | **NOT VERIFIED** |
| P4-06 | 去重与多样性 | P4-04 | **NOT VERIFIED** |
| P4-07 | 检索降级与超时 | P4-03 | **NOT VERIFIED** |
| P4-08 | 缓存隔离与 TTL | P1/P4-01 | **NOT VERIFIED** |
| P4-09 | 检索 trace 与指标 | P0/P7 | **NOT VERIFIED** |
| P4-10 | 检索回归集 | P6 | **NOT VERIFIED** |

## 11. P5 实施任务设计

| ID | 任务 | 依赖 | 状态 |
|---|---|---|---|
| P5-01 | Rerank Gateway 与 Provider 接口 | P4 | **NOT VERIFIED** |
| P5-02 | 批处理、超时、重试、熔断 | P5-01 | **NOT VERIFIED** |
| P5-03 | 主备模型与融合分降级 | P5-01 | **NOT VERIFIED** |
| P5-04 | 重排前后排名记录 | P5-01 | **NOT VERIFIED** |
| P5-05 | Context Builder token 预算 | P4-01 | **NOT VERIFIED** |
| P5-06 | 引用编号与验证器 | P5-05 | **NOT VERIFIED** |
| P5-07 | 前端引用展开接口 | P5-06 | **NOT VERIFIED** |
| P5-08 | 重排/引用评测 | P6 | **NOT VERIFIED** |
| P5-09 | 成本与延迟指标 | P7 | **NOT VERIFIED** |
| P5-10 | 敏感数据供应商策略 | P1/P5-01 | **NOT VERIFIED** |

## 12. 预计文件变更清单

仅为设计预估，未实施。

| 区域 | 预计文件/目录 | 状态 |
|---|---|---|
| 检索接口 | `backend/app/retrieval/` | **NOT VERIFIED** |
| Query 处理 | `backend/app/retrieval/query/` | **NOT VERIFIED** |
| 向量适配器 | `backend/app/retrieval/providers/` | **NOT VERIFIED** |
| Rerank | `backend/app/retrieval/rerank/` | **NOT VERIFIED** |
| Context/Citation | `backend/app/retrieval/context/` | **NOT VERIFIED** |
| API | `backend/app/api/v1/chat.py` | **NOT VERIFIED** |
| 测试 | `backend/tests/retrieval/` | **NOT VERIFIED** |

## 13. 测试计划

| 测试 | 证据 | 状态 | 验收 |
|---|---|---|---|
| 融合算法单元 | `EV-M` | **NOT VERIFIED** | 可解释排序 |
| ACL 过滤集成 | `EV-I` | **NOT VERIFIED** | 0 越权候选 |
| 查询改写回归 | `EV-I` | **NOT VERIFIED** | 原查询/改写均可追溯 |
| 混合检索基线 | `EV-I` | **NOT VERIFIED** | Recall/NDCG 达标 |
| 真实 Embedding | `EV-R` | **BLOCKED** | 凭据批准 |
| 真实 Rerank | `EV-R` | **BLOCKED** | 凭据批准 |
| 重排降级 | `EV-S` | **NOT VERIFIED** | 超时/429 可显式降级 |
| 引用完整性 | `EV-I` | **NOT VERIFIED** | 引用可定位且不被篡改 |
| 缓存隔离 | `EV-I` | **NOT VERIFIED** | 跨租户 0 命中 |
| 端到端 SSE | `EV-R` | **BLOCKED** | 真实模型链路可用 |

## 14. 验收条件

| 条件 | 状态 | 门禁 |
|---|---|---|
| 检索结果可解释 | **NOT VERIFIED** | 保留每路分数、融合、重排 |
| 权限强制 | **NOT VERIFIED** | 越权测试全拒绝 |
| 质量提升 | **NOT VERIFIED** | 相对当前基线有统计证据 |
| 降级可见 | **NOT VERIFIED** | 不允许静默假装成功 |
| 引用可用 | **NOT VERIFIED** | 前端可定位原文 |
| 成本可测 | **NOT VERIFIED** | 每次检索/Rerank 有指标 |
| 真实模型验证 | **BLOCKED** | 凭证到位前不可 PASS |

## 15. 风险与回滚

| 风险 | 状态 | 缓解 | 回滚 |
|---|---|---|---|
| 改写引入语义漂移 | **NOT VERIFIED** | 保留原查询与改写版本 | 禁用改写 |
| 重排模型不稳定 | **NOT VERIFIED** | 主备与质量门禁 | 回退融合分排序 |
| ACL 过滤遗漏 | **NOT VERIFIED** | 强制查询过滤 + 负向测试 | 关闭新检索路径 |
| 缓存污染 | **NOT VERIFIED** | 版本/ACL/TTL | 清空缓存并切回冷路径 |
| 外部供应商超时 | **NOT VERIFIED** | 熔断与降级 | 使用备用/规则排序 |
| 成本失控 | **NOT VERIFIED** | 预算、批处理、路由 | 降级或限流 |

## 16. 结论

**PASS**：P4/P5 的检索、重排、上下文、缓存、测试和验收边界已完成设计。

**FAIL**：当前实现只有固定单库混合检索和外部重排，不满足专业级要求。

**BLOCKED**：真实 Embedding、Rerank 和 SSE 质量未验证。

**NOT VERIFIED**：P4/P5 未开始，任何检索/重排质量结论均不成立。
