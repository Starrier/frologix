"""
Tool Sandbox：包住有副作用/外呼的 Agent 工具。

能力：
  - allowlist：仅允许登记过的工具名
  - dry-run（CS_AGENT_SANDBOX=true）：不打真实 BFF，走调用方提供的 sandbox_fn
  - 超时上限：限制 CS_TOOL_TIMEOUT_SECONDS 最大值

这不是代码执行沙箱（E2B/Modal）；本项目无任意 code_exec。
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, Optional

ALLOWED_TOOLS = frozenset(
    {
        "order_summary",
        "recent_orders",
        "delivery_hint",
    }
)

_MAX_TIMEOUT_SECONDS = 30.0


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def is_sandbox_mode() -> bool:
    """默认 true：开源学习安全默认，不误调生产 BFF。"""
    return _env_flag("CS_AGENT_SANDBOX", True)


def tool_timeout_seconds() -> float:
    try:
        raw = float(os.getenv("CS_TOOL_TIMEOUT_SECONDS", "8"))
    except ValueError:
        raw = 8.0
    return max(0.5, min(raw, _MAX_TIMEOUT_SECONDS))


def assert_tool_allowed(tool_name: str) -> None:
    if tool_name not in ALLOWED_TOOLS:
        raise PermissionError(f"tool not allowlisted: {tool_name}")


def sandbox_meta(tool_name: str) -> Dict[str, Any]:
    return {
        "sandbox": is_sandbox_mode(),
        "tool": tool_name,
        "timeoutSeconds": tool_timeout_seconds(),
    }


def invoke(
    tool_name: str,
    live_fn: Callable[..., Any],
    *,
    sandbox_fn: Callable[..., Any],
    kwargs: Optional[Dict[str, Any]] = None,
) -> Any:
    """
    统一工具入口：白名单 → sandbox 则 sandbox_fn，否则 live_fn。
    sandbox_fn / live_fn 由业务模块提供，避免循环依赖。
    """
    assert_tool_allowed(tool_name)
    kwargs = kwargs or {}
    if is_sandbox_mode():
        return sandbox_fn(**kwargs)
    return live_fn(**kwargs)
