# P15 Provider Probe 真实探测证据

探测时间：2026-12-01 15:24 (Asia/Shanghai)
环境：rag-dev 容器（python:3.12-slim），backend 代码 @ feb8565 + P15 改动
凭据：DASHSCOPE_API_KEY 已配置但无效（len=35），未打印密钥内容

命令：python -c "from app.services import provider_gateway as gw; [print(...) for st in gw.probe_all()]"

结果（脱敏）：
- llm     dashscope  FAIL    lat=287.756ms  code=provider_auth  category=auth  detail=模型服务鉴权失败，请检查 API Key 或凭据权限。
- embedding local_hash PASS   lat=None        code=(空)           detail=本地确定性哈希嵌入（模拟能力，非语义模型）
- rerank  dashscope  FAIL    lat=132.652ms  code=provider_auth  category=auth  detail=模型服务鉴权失败，请检查 API Key 或凭据权限。
- ocr     dashscope  CONFIGURED lat=None     detail=凭据已配置，需通过文档解析验证
- judge   dashscope  CONFIGURED lat=None     detail=凭据已配置，需通过评估任务验证

结论：真实 DashScope 调用（LLM/Rerank）因凭据无效返回 HTTP 401 invalid_api_key，
被正确分类为 provider_auth，并记录延迟与脱敏文案。未伪装为成功。
Embedding 保持 local_hash（明确标注为模拟能力，非真实语义 Embedding）。