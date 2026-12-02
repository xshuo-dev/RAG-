"""Baseline security response headers for all HTTP responses."""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.types import ASGIApp


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach defensive response headers without breaking the API contract."""

    HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "X-XSS-Protection": "1; mode=block",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    }

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for name, value in self.HEADERS.items():
            if name == "Content-Security-Policy" and request.url.path.startswith(
                ("/docs", "/redoc", "/openapi.json")
            ):
                continue
            response.headers.setdefault(name, value)
        return response


def add_security_headers(app: ASGIApp) -> None:
    app.add_middleware(SecurityHeadersMiddleware)
