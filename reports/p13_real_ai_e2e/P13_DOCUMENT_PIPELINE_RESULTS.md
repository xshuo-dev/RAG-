# P13 文档处理链路结果

- 时间：2026-12-01
- 分支：`feat/v2-real-ai-e2e`
- 隔离环境：`rag-p13-backend` + 命名卷 `rag-p13-e2e`
- 状态：PASS

## 一、执行链路

创建知识库 → 上传 4 类文档 → 解析 → 分块 → Embedding → 入库。每步验证真实数据，非仅 HTTP 200。

## 二、上传与解析结果

| 文档 | 类型 | HTTP | 状态 | Chunk 数 | 解析器 | 索引状态 |
| --- | --- | --- | --- | --- | --- | --- |
| policy.txt | txt | 201 | ready | 3 | 文本解析 | published |
| after_sales.md | md | 201 | ready | 5 | 文本解析 | published |
| membership.docx | docx | 201 | ready | 3 | docx 解析 | published |
| payment.pdf | pdf | 201 | ready | 1 | pdf 解析 | published |

## 三、Chunk 内容与元数据（真实校验）

逐文档抽查首个分块的内容与元数据，验证分块真实、与文档关联、元数据完整：

- **after_sales.md**：chunk_count=5，首个 chunk 为标题分块 `售后与退换货流程`，kind=heading，ordinal=0，page=1。
- **membership.docx**：chunk_count=3，首个 chunk `会员权益说明`，kind=heading。
- **payment.pdf**：chunk_count=1，首个 chunk 文本 `Payment and Refund Rules\nRefunds are processed to the origin...`，kind=page，char_count=154，英文内容完整提取。
- **policy.txt**：chunk_count=3，首个 chunk 为退货政策段落，kind=paragraph，char_count=68，中文内容完整。

> 控制台对中文显示的乱码是终端编码显示问题，接口返回的 char_count 与内容长度一致，文本实际正确。

## 四、索引状态

- 文档归属默认知识库（kb_id=1，既有行为，上传接口不指定 kb）。
- `GET /api/knowledge-bases/1/index-status`：`status=ready`，`document_count=4`，`indexed_documents=4`，无失败文档。
- 新建隔离库 kb_id=2：`document_count=0`，确认文档落到默认库而非误入新库。

## 五、结论

TXT / MD / PDF / DOCX 四类文档的解析、分块、Embedding、索引全链路真实通过，分块内容与元数据可核查。**PASS**。
