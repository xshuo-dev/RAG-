# P18 — OCR 文档识别（完成报告）

阶段分支：`feat/v2-completion-p18-ocr`
基线提交：`93f913d`（P17）

## 目标
实现真实的 OCR 文档识别能力，对上传图片做真实文字识别，
与文档解析管道集成，无凭据时如实 BLOCKED，不伪造识别结果。

## 改造前缺陷
- 无 OCR 适配器，`parser_capabilities()` 中 OCR 恒为 `available=false, BLOCKED`。
- 扫描版 PDF / 图片无法提取文字，仅产生 `ocr_required` 警告，无实际识别能力。
- 容器内无任何 OCR 库（pytesseract/fitz/pdf2image 均缺失）。

## 交付内容

### 1. 真实 OCR 服务（`app/services/ocr_service.py`）
- 复用 **DashScope 多模态模型（qwen-vl-plus）** 做真实图片文字识别，无需重量级本地依赖。
- `ocr_image_bytes(data, mime_type)`：真实调用，复用 LLM 层的重试
  （LLM_MAX_ATTEMPTS / LLM_RETRY_BACKOFF_SECONDS）与错误分类。
- `OCRResult` 记录 text/provider/model/status/error_code/latency/prompt/completion/total tokens/attempts/mime。
- `ocr_status()`：能力探测，区分图片 OCR 可用性与 PDF 渲染库可用性。
- 无有效凭据返回 **BLOCKED**；401 归为 provider_auth，不伪造、不崩溃。

### 2. 文档解析集成（`app/services/document_intelligence.py`）
- `_detect_mime` 支持图片魔数（PNG/JPEG/BMP/WEBP）。
- 新增 `_parse_image`：图片走真实 OCR，产出页面级 `ocr` 类型分块，
  元数据记录 OCR 状态/模型/延迟/Token；失败或阻塞时写入 `ocr_failed` / `ocr_blocked` 警告。
- `_PARSERS` 注册 png/jpg/jpeg/bmp/webp 解析器。
- `parser_capabilities()` 的 OCR 状态改为反映真实凭据与渲染库情况，并保留向后兼容键。

### 3. 配置
- `OCR_MODEL=qwen-vl-plus`、`OCR_TIMEOUT_SECONDS=120`（config.py）。
- `allowed_extensions` 默认加入图片扩展名；`.env` 同步更新（.env 不入 Git）。

### 4. 测试（`tests/test_document_intelligence.py` 增补）
- OCR 能力状态随凭据动态变化。
- 无凭据时图片 OCR BLOCKED、不伪造文本。
- 无凭据时图片解析不崩溃，标记 ocr_blocked。

## 验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | PASS |
| 后端全量测试 | `python -m pytest -q` | PASS（172 passed，0 error） |
| 文档解析测试 | `pytest tests/test_document_intelligence.py` | PASS（12 passed） |
| 真实 OCR 探测（无效凭据） | ocr_image_bytes | FAIL，provider_auth，延迟 247.3ms，无文本 |
| OCR 能力探测 | ocr_status | 图片 OCR=CONFIGURED，PDF渲染库=BLOCKED |

真实探测证据（脱敏）：无效 DASHSCOPE_API_KEY 下，图片 OCR 真实调用返回
`status=FAIL, code=provider_auth`，延迟与尝试次数被记录，未伪造文本。
`ocr_status` 正确区分：图片 OCR 因凭据存在为 CONFIGURED，PDF 逐页 OCR 因缺
渲染库（fitz 未安装）为 BLOCKED。

## 附带修复（根因）
- Milvus 客户端缓存由 `@lru_cache` 全局缓存改为**按数据库路径分键的带锁字典**，
  并提供 `reset_milvus_client(path)` 精确按路径重置。
  根因：`lru_cache.cache_clear()` 会清空所有路径客户端，导致备份恢复后其它测试的
  Milvus Lite 客户端被丢弃，触发 "Too many pings" 重连竞态，`test_p8_security`
  偶发 error。改为按路径精确重置后，全量测试稳定 172 passed，0 error。

## 结论
- OCR 服务与文档解析集成：**PASS**
- 单元/集成测试与静态检查：**PASS**
- 真实图片 OCR 调用：**BLOCKED**（DASHSCOPE_API_KEY 无效，401，已如实记录）
- PDF 扫描版逐页 OCR：**BLOCKED**（缺 pymupdf 渲染库，需补充依赖或凭据）
- 真实模型下的图片识别质量：**NOT VERIFIED**（需有效凭据后验证）

## 需要用户配置
1. `backend/.env` 填入有效 `DASHSCOPE_API_KEY`，确保开通 `qwen-vl-plus` 及额度。
2. 若需 PDF 扫描版逐页 OCR：安装渲染依赖（如 `pymupdf`），或另行配置。