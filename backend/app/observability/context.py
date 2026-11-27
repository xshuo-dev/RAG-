"""Async-safe request/span context propagated through sync and async handlers."""
from __future__ import annotations

import re
import secrets
from contextvars import ContextVar

_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_TRACE_ID = re.compile(r"^[0-9a-f]{32}$")

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")
span_id_var: ContextVar[str] = ContextVar("span_id", default="")
user_id_var: ContextVar[int | None] = ContextVar("user_id", default=None)


def new_request_id() -> str:
    return "req_" + secrets.token_hex(8)


def new_trace_id() -> str:
    return secrets.token_hex(16)


def new_span_id() -> str:
    return secrets.token_hex(8)


def normalize_request_id(value: str | None) -> str:
    if value and _REQUEST_ID.fullmatch(value):
        return value
    return new_request_id()


def normalize_trace_id(value: str | None) -> str:
    if value and _TRACE_ID.fullmatch(value.lower()):
        return value.lower()
    return new_trace_id()


def bind_user(user_id: int | None) -> None:
    user_id_var.set(user_id)


def current_context() -> dict:
    return {
        "request_id": request_id_var.get(),
        "trace_id": trace_id_var.get(),
        "span_id": span_id_var.get(),
        "user_id": user_id_var.get(),
    }


def reset_context() -> None:
    request_id_var.set("")
    trace_id_var.set("")
    span_id_var.set("")
    user_id_var.set(None)

