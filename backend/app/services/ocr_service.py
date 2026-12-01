"""P18 OCR 文档识别服务。

用 DashScope 多模态模型（qwen-vl-plus）对图片做真实文字识别，输出页面级文本。

设计约束：
- 真实调用 DashScope，复用 LLM 的重试与错误分类，绝不伪造识别结果。
- 无有效凭据时返回 BLOCKED，不假装识别成功。
- 记录模型、延迟、Token 与状态，便于审计。
- 扫描版 PDF 的逐页识别依赖页面渲染库（如 pymupdf）；未安装渲染库时，
  PDF 逐页 OCR 明确 BLOCKED，但直接上传图片的 OCR 仍可真实执行。
"""
from __future__ import annotations

import base64
import time
from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.observability.llm_usage import (
    record_generation_blocked,
    record_generation_failure,
    record_usage,
)
from app.observability.metrics import metrics
from app.services.provider_errors import (
    ProviderHTTPError,
    classify_status,
    error_body,
)

OCR_PROMPT = (
    "请提取图片中的全部文字内容，保持原有阅读顺序与段落结构，"
    "直接输出识别到的文本，不要添加解释或额外说明。"
)

# 允许直接送 OCR 的图片 MIME
_IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "bmp": "image/bmp",
    "webp": "image/webp",
}


class OCRBlocked(RuntimeError):
    """OCR 因凭据或渲染依赖缺失而无法执行。"""

    def __init__(self, reason: str, code: str = "ocr_blocked"):
        super().__init__(reason)
        self.reason = reason
        self.code = code


@dataclass
class OCRResult:
    text: str = ""
    provider: str = ""
    model: str = ""
    status: str = "NOT VERIFIED"
    error_code: str = ""
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    attempts: int = 0
    mime_type: str = ""
    degraded_note: str = ""

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "error_code": self.error_code,
            "latency_ms": round(self.latency_ms, 3),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "attempts": self.attempts,
            "mime_type": self.mime_type,
            "degraded_note": self.degraded_note,
        }


def _ensure_credentials() -> None:
    # OCR 固定使用 DashScope 多模态模型，与 LLM_PROVIDER 解耦。
    if not settings.dashscope_api_key:
        raise OCRBlocked("DASHSCOPE_API_KEY 未配置，OCR 不可用", "ocr_blocked")
    if not settings.dashscope_llm_base_url:
        raise OCRBlocked("DASHSCOPE_LLM_BASE_URL 未配置，OCR 不可用", "ocr_endpoint")


def ocr_image_bytes(data: bytes, mime_type: str = "image/png") -> OCRResult:
    """对图片字节执行一次真实 OCR，返回页面文本与调用统计。"""
    result = OCRResult(provider="dashscope", model=settings.ocr_model, mime_type=mime_type)
    try:
        _ensure_credentials()
    except OCRBlocked as exc:
        metrics.increment("llm_requests_total", {"result": "blocked", "source": "ocr"})
        record_generation_blocked("ocr")
        result.status = "BLOCKED"
        result.error_code = exc.code
        return result

    if not data:
        result.status = "FAIL"
        result.error_code = "ocr_empty_image"
        return result

    b64 = base64.b64encode(data).decode("ascii")
    data_url = f"data:{mime_type};base64,{b64}"
    url = f"{settings.dashscope_llm_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.dashscope_api_key}"}
    body = {
        "model": settings.ocr_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "stream": False,
    }

    max_attempts = max(1, settings.llm_max_attempts)
    started = time.perf_counter()
    for attempt in range(1, max_attempts + 1):
        result.attempts = attempt
        try:
            response = httpx.post(url, json=body, headers=headers, timeout=settings.ocr_timeout_seconds)
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                code = classify_status(exc.response.status_code, error_body(exc.response))
                raise ProviderHTTPError(exc.response.status_code, code) from exc
            data_json = response.json()
            usage = data_json.get("usage") or {}
            result.prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
            result.completion_tokens = int(usage.get("completion_tokens", 0) or 0)
            result.total_tokens = int(usage.get("total_tokens", 0) or 0)
            content = data_json["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") for part in content if isinstance(part, dict)
                )
            result.text = str(content or "")
            result.status = "PASS"
            result.latency_ms = (time.perf_counter() - started) * 1000.0
            result.degraded_note = "" if attempt == 1 else f"attempts={attempt}"
            metrics.increment("llm_requests_total", {"result": "success", "source": "ocr"})
            record_usage(
                source="ocr",
                model=settings.ocr_model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.total_tokens,
                usage_reported=bool(usage),
            )
            return result
        except ProviderHTTPError as exc:
            result.error_code = exc.message
            if exc.message in {"provider_timeout", "provider_network", "provider_rate_limited", "provider_unavailable"}:
                if attempt < max_attempts:
                    time.sleep(settings.llm_retry_backoff_seconds * attempt)
                    continue
            result.status = "FAIL"
            result.latency_ms = (time.perf_counter() - started) * 1000.0
            metrics.increment("llm_requests_total", {"result": "failure", "code": exc.message, "source": "ocr"})
            record_generation_failure("ocr", exc.message)
            return result
        except httpx.HTTPError as exc:
            result.error_code = "provider_timeout" if isinstance(exc, httpx.TimeoutException) else "provider_network"
            if attempt < max_attempts:
                time.sleep(settings.llm_retry_backoff_seconds * attempt)
                continue
            result.status = "FAIL"
            result.latency_ms = (time.perf_counter() - started) * 1000.0
            metrics.increment("llm_requests_total", {"result": "failure", "code": result.error_code, "source": "ocr"})
            record_generation_failure("ocr", result.error_code)
            return result
    result.latency_ms = (time.perf_counter() - started) * 1000.0
    return result


def ocr_status() -> dict:
    """OCR 能力状态：配置与凭据状态，不暴露密钥。"""
    configured = bool(settings.dashscope_api_key) and bool(settings.dashscope_llm_base_url)
    renderer_available = _pdf_renderer_available()
    return {
        "provider": "dashscope",
        "model": settings.ocr_model,
        "configured": configured,
        "state": "CONFIGURED" if configured else "BLOCKED",
        "pdf_renderer_available": renderer_available,
        "pdf_ocr_state": "AVAILABLE" if (configured and renderer_available) else (
            "BLOCKED" if not renderer_available else "CONFIGURED"
        ),
        "detail": (
            "凭据与渲染库均就绪"
            if configured and renderer_available
            else ("缺少 OCR 渲染库，PDF 逐页 OCR 不可用" if renderer_available is False and configured
                  else "DASHSCOPE_API_KEY 未配置")
        ),
    }


def _pdf_renderer_available() -> bool:
    """检查是否存在可用于把 PDF 页面渲染为图片的库。"""
    try:
        import fitz  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False
