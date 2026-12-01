"""Provider 调用错误分类：把底层 HTTP/连接异常归一为可识别的 Provider 错误。

用于 SSE 错误事件与前端提示，保证 401（鉴权失败）、429（限流）、
连接中断等情形能被明确区分，而不是统一落到普通回答失败。
"""
from __future__ import annotations

import re


class ProviderHTTPError(RuntimeError):
    """Provider 返回了非 2xx HTTP 响应。"""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class ProviderStreamError(RuntimeError):
    """Provider 流式连接中断（超时、连接重置等）。"""

    def __init__(self, message: str, code: str = "stream_interrupted") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


# 错误码 -> (用户可见文案, 分类标签)
_ERROR_CATALOG: dict[str, tuple[str, str]] = {
    "provider_auth": ("模型服务鉴权失败，请检查 API Key 或凭据权限。", "auth"),
    "provider_permission": ("当前凭据无权访问该模型或服务，请检查权限或模型授权。", "permission"),
    "provider_quota": ("账户额度或余额不足，请检查账户额度与计费。", "quota"),
    "provider_rate_limited": ("模型服务请求过于频繁，请稍后重试。", "rate_limit"),
    "provider_endpoint": ("模型服务地址或路由无效，请检查服务端点配置。", "endpoint"),
    "provider_model": ("请求的模型不存在或不可用，请检查模型名称。", "model"),
    "provider_timeout": ("模型服务请求超时，请稍后重试或降低请求规模。", "timeout"),
    "provider_network": ("模型服务连接中断，请检查网络后重试。", "network"),
    "provider_invalid_response": ("模型服务返回了无法解析的响应，请稍后重试。", "invalid_response"),
    "provider_unavailable": ("模型服务暂时不可用，请稍后重试。", "unavailable"),
    "provider_blocked": ("模型服务未配置或凭据不可用，无法生成回答。", "unavailable"),
    "embedding_error": ("查询向量化失败，请稍后重试。", "embedding"),
    "retrieval_error": ("检索失败，请稍后重试。", "retrieval"),
    "stream_interrupted": ("流式连接中断，请重新发起请求。", "stream"),
    "conversation_not_found": ("会话不存在。", "conversation"),
    "llm_error": ("生成回答失败，请稍后重试。", "unknown"),
}


def classify_status(status_code: int, body: dict | str | None = None) -> str:
    """按 HTTP 状态码 + 响应体返回错误码，区分鉴权/权限/额度/限流/端点/模型等。

    优先解析 DashScope/OpenAI 风格错误体中的 code/message，再回退到状态码，
    避免把所有错误统一归为 401 或 500。
    """
    text = _body_text(body)
    # 额度/余额优先：DeepSeek 余额不足返回 402，且错误体 code 常为
    # invalid_request_error，若先解析 code 会被误判。必须在 401/400 之前判定。
    if status_code == 402 or any(hint in text for hint in _QUOTA_HINTS):
        return "provider_quota"
    if status_code == 429:
        return "provider_rate_limited"
    if status_code == 401:
        return "provider_auth"
    if status_code == 403:
        return "provider_permission"
    if any(hint in text for hint in _MODEL_HINTS):
        return "provider_model"
    code = _body_error_code(body)
    if code:
        mapped = _map_body_code(code)
        if mapped != "provider_invalid_response":
            return mapped
    if status_code == 404:
        return "provider_endpoint"
    if status_code == 408:
        return "provider_timeout"
    if 400 <= status_code < 500:
        return "provider_model"
    if status_code >= 500:
        return "provider_unavailable"
    return "provider_unavailable"


_QUOTA_HINTS = (
    "insufficient balance",
    "insufficient_quota",
    "insufficient quota",
    "quota exceeded",
    "exceeded your current quota",
    "arrearage",
    "billing",
    "余额不足",
    "欠费",
)

_MODEL_HINTS = (
    "model not found",
    "model_not_found",
    "model does not exist",
    "invalid model",
    "unknown model",
    "model not exist",
)


def _body_text(body: dict | str | None) -> str:
    """把错误体中的 message/code/type 拼接为小写文本，仅用于分类。"""
    if body is None:
        return ""
    if isinstance(body, str):
        return body.lower()
    parts: list[str] = []
    for key in ("message", "code", "type", "error_code", "err_code"):
        value = body.get(key)
        if isinstance(value, str):
            parts.append(value)
    error = body.get("error")
    if isinstance(error, dict):
        for key in ("message", "code", "type"):
            value = error.get(key)
            if isinstance(value, str):
                parts.append(value)
    elif isinstance(error, str):
        parts.append(error)
    return " ".join(parts).lower()


def _body_error_code(body: dict | str | None) -> str | None:
    """从错误响应体提取厂商错误码。"""
    if body is None:
        return None
    if isinstance(body, str):
        return None
    for key in ("code", "error", "error_code", "err_code"):
        value = body.get(key)
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict) and isinstance(value.get("code"), str):
            return value["code"]
    error = body.get("error")
    if isinstance(error, dict) and isinstance(error.get("type"), str):
        return error["type"]
    return None


_BODY_CODE_MAP: dict[str, str] = {
    "invalid_api_key": "provider_auth",
    "invalidapikey": "provider_auth",
    "invalid_apikey": "provider_auth",
    "unauthorized": "provider_auth",
    "authentication_error": "provider_auth",
    "access_denied": "provider_permission",
    "forbidden": "provider_permission",
    "permission_denied": "provider_permission",
    "insufficient_quota": "provider_quota",
    "quota_exceeded": "provider_quota",
    "insufficient_balance": "provider_quota",
    "arrearage": "provider_quota",
    "throttling": "provider_rate_limited",
    "throttling_rate_limit": "provider_rate_limited",
    "rate_limit": "provider_rate_limited",
    "rate_limit_exceeded": "provider_rate_limited",
    "model_not_found": "provider_model",
    "modelnotfound": "provider_model",
    "invalid_model": "provider_model",
    "model_unavailable": "provider_model",
    "unsupported_model": "provider_model",
    "endpoint_not_found": "provider_endpoint",
    "request_timeout": "provider_timeout",
    "timeout": "provider_timeout",
    "internal_error": "provider_unavailable",
    "service_unavailable": "provider_unavailable",
}


def _map_body_code(code: str) -> str:
    lowered = code.lower().replace("-", "_")
    if lowered in _BODY_CODE_MAP:
        return _BODY_CODE_MAP[lowered]
    for key, value in _BODY_CODE_MAP.items():
        if key in lowered:
            return value
    return "provider_invalid_response"


def user_message(code: str) -> str:
    """返回错误码对应的用户可见文案（不含敏感堆栈）。"""
    entry = _ERROR_CATALOG.get(code)
    if entry is not None:
        return entry[0]
    return _ERROR_CATALOG["llm_error"][0]


_SECRET_PATTERNS = (
    (re.compile(r"sk-[A-Za-z0-9_\-]{6,}"), "sk-***"),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]{6,}"), r"\1 ***"),
    (
        re.compile(r"(?i)\b(api[_\-]?key|authorization)\b\s*[:=]\s*[^\s,;]+"),
        r"\1=***",
    ),
)


def redact_secrets(text: str) -> str:
    """脱敏文本中的 API Key / Bearer Token，防止错误回显泄漏凭据。"""
    if not text:
        return text
    redacted = text
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def error_body(response) -> dict | None:
    """尽力解析错误响应体用于错误分类，失败返回 None，不抛异常、不回显密钥。"""
    try:
        data = response.json()
    except Exception:  # noqa: BLE001
        try:
            text = response.text
            return {"message": text} if text else None
        except Exception:  # noqa: BLE001
            return None
    if isinstance(data, dict):
        return data
    return {"message": str(data)}


def error_payload(code: str, message: str | None = None, status: str = "FAIL") -> dict:
    """构造统一 SSE error 载荷：code / message / category / status / trace_id。"""
    _, category = _ERROR_CATALOG.get(code, _ERROR_CATALOG["llm_error"])
    return {
        "code": code,
        "message": redact_secrets(message or user_message(code)),
        "category": category,
        "status": status,
    }
