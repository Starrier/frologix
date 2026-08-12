"""
可选内网鉴权：FROLOGIX_INTERNAL_TOKEN + X-Frologix-Internal-Token。
未配置 token 时仅允许本机访问（本地学习默认）。
"""

from __future__ import annotations

import os
from functools import wraps
from typing import Callable, Optional, TypeVar

from flask import abort, request

F = TypeVar("F", bound=Callable)


def _configured_token() -> Optional[str]:
    raw = (
        os.getenv("FROLOGIX_INTERNAL_TOKEN")
        or os.getenv("CS_INTERNAL_TOKEN")
        or os.getenv("FROSTCHAIN_AI_INTERNAL_TOKEN")
        or ""
    ).strip()
    return raw or None


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or ""


def _is_loopback(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("127.")


def verify_internal_request() -> None:
    token = _configured_token()
    if not token:
        if not _is_loopback(_client_ip()):
            abort(
                401,
                description="FROLOGIX_INTERNAL_TOKEN 未配置，仅允许本机访问",
            )
        return
    header = (
        request.headers.get("X-Frologix-Internal-Token")
        or request.headers.get("X-Frostchain-Internal-Token")
        or ""
    ).strip()
    if header != token:
        abort(401, description="无效的内网访问凭证")


def require_internal_access(view: F) -> F:
    @wraps(view)
    def wrapper(*args, **kwargs):
        verify_internal_request()
        return view(*args, **kwargs)

    return wrapper  # type: ignore[misc]
