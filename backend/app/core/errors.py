"""统一 API 错误结构。

所有新增业务接口通过 api_error 抛出 HTTPException，
响应体统一为 {code, message, details, trace_id}，便于前端一致处理。
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.observability.context import current_context


def api_error(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
) -> HTTPException:
    """构造带统一错误结构（code/message/details/trace_id）的 HTTPException。"""
    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": message,
            "details": details,
            "trace_id": current_context().get("trace_id", ""),
        },
    )
