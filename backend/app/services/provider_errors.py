"""Provider 调用错误分类：把底层 HTTP/连接异常归一为可识别的 Provider 错误。

用于 SSE 错误事件与前端提示，保证 401（鉴权失败）、429（限流）、
连接中断等情形能被明确区分，而不是统一落到普通回答失败。
"""
from __future__ import annotations


class ProviderHTTPError(RuntimeError):
    """Provider 返回了非 2xx HTTP 响应。"""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class ProviderStreamError(RuntimeError):
    """Provider 流式连接中断（超时、连接重置等）。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


# 错误码 -> (用户可见文案, 分类标签)
_ERROR_CATALOG: dict[str, tuple[str, str]] = {
    "provider_auth": ("模型服务鉴权失败，请检查 API Key 或凭据权限。", "auth"),
    "provider_rate_limited": ("模型服务请求过于频繁，请稍后重试。", "rate_limit"),
    "provider_unavailable": ("模型服务暂时不可用，请稍后重试。", "unavailable"),
    "provider_blocked": ("模型服务未配置或凭据不可用，无法生成回答。", "unavailable"),
    "embedding_error": ("查询向量化失败，请稍后重试。", "embedding"),
    "retrieval_error": ("检索失败，请稍后重试。", "retrieval"),
    "stream_interrupted": ("流式连接中断，请重新发起请求。", "stream"),
    "conversation_not_found": ("会话不存在。", "conversation"),
    "llm_error": ("生成回答失败，请稍后重试。", "unknown"),
}


def classify_status(status_code: int) -> str:
    """按 HTTP 状态码返回错误码。"""
    if status_code == 401:
        return "provider_auth"
    if status_code == 429:
        return "provider_rate_limited"
    if status_code >= 500:
        return "provider_unavailable"
    return "provider_unavailable"


def user_message(code: str) -> str:
    """返回错误码对应的用户可见文案（不含敏感堆栈）。"""
    return _ERROR_CATALOG.get(code, _ERROR_CATALOG["llm_error"][0])


def error_payload(code: str, message: str | None = None, status: str = "FAIL") -> dict:
    """构造统一 SSE error 载荷：code / message / category / status / trace_id。"""
    _, category = _ERROR_CATALOG.get(code, _ERROR_CATALOG["llm_error"])
    return {
        "code": code,
        "message": message or user_message(code),
        "category": category,
        "status": status,
    }
