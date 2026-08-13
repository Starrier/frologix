"""
客服 Agent 订单工具：可选 HTTP 回调到业务 BFF；默认经 Tool Sandbox。

Env:
  CS_AGENT_SANDBOX=true（默认）→ 不打真实 BFF，返回演示数据
  FROLOGIX_BFF_INTERNAL_URL / CS_BFF_BASE_URL
  FROLOGIX_INTERNAL_TOKEN / CS_INTERNAL_TOKEN
  CS_TOOL_TIMEOUT_SECONDS（上限 30s）
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

_ORDER_NO_INLINE = re.compile(
    r"(?:订单号|订单编号|单号)[：:\s]*([A-Za-z0-9_-]{6,40})",
    re.I,
)
_ORDER_TOKEN = re.compile(r"\b([A-Za-z0-9]{10,32})\b")
_ORDER_SHAPE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{5,39}$")

_DEMO_ORDERS: Dict[str, Dict[str, Any]] = {
    "DEMO20260001": {
        "found": True,
        "orderNumber": "DEMO20260001",
        "status": "配送中",
        "message": "订单 DEMO20260001 状态：配送中，预计今日送达（演示数据）。",
        "createdTime": "2026-08-01 10:00:00",
    }
}


def extract_order_number(text: str) -> Optional[str]:
    if not text:
        return None
    m = _ORDER_NO_INLINE.search(text)
    if m:
        return m.group(1).strip()
    for token in _ORDER_TOKEN.findall(text):
        if len(token) >= 10 and not token.isdigit():
            return token
        if len(token) >= 12:
            return token
    return None


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            ins = cur[j - 1] + 1
            delete = prev[j] + 1
            sub = prev[j - 1] + (0 if ca == cb else 1)
            cur.append(min(ins, delete, sub))
        prev = cur
    return prev[-1]


def suggest_order_number(
    candidate: str, *, known: Optional[Dict[str, Any]] = None, max_distance: int = 2
) -> Optional[str]:
    """对疑似打错的订单号给出最近已知单号建议（不自动替换）。"""
    c = (candidate or "").strip().upper()
    if not c:
        return None
    pool = known if known is not None else _DEMO_ORDERS
    best: Optional[str] = None
    best_d = max_distance + 1
    for key in pool:
        k = str(key).upper()
        if k == c:
            return None
        d = _edit_distance(c, k)
        if d < best_d:
            best_d = d
            best = str(key)
    if best is not None and 1 <= best_d <= max_distance:
        return best
    return None


def validate_order_number(candidate: str) -> Dict[str, Any]:
    """
    工具执行前校验订单号。
    不静默纠错：格式不对或疑似打错时返回 needs_clarify + suggestion。
    """
    raw = (candidate or "").strip()
    if not raw:
        return {
            "ok": False,
            "needs_clarify": True,
            "order_number": "",
            "suggestion": None,
            "message": "请提供订单号，例如 DEMO20260001。",
        }
    normalized = raw.upper()
    if not _ORDER_SHAPE.match(normalized):
        return {
            "ok": False,
            "needs_clarify": True,
            "order_number": raw,
            "suggestion": suggest_order_number(normalized),
            "message": (
                f"订单号「{raw}」格式不正确（需 6–40 位字母数字）。"
                "请核对后重新发送。"
            ),
        }
    suggestion = suggest_order_number(normalized)
    if suggestion:
        return {
            "ok": False,
            "needs_clarify": True,
            "order_number": normalized,
            "suggestion": suggestion,
            "message": (
                f"未找到订单「{normalized}」。"
                f"您是否指「{suggestion}」？请回复正确订单号确认。"
            ),
        }
    return {
        "ok": True,
        "needs_clarify": False,
        "order_number": normalized,
        "suggestion": None,
        "message": "",
    }


def _bff_base() -> str:
    return (
        os.getenv("FROLOGIX_BFF_INTERNAL_URL")
        or os.getenv("CS_BFF_BASE_URL")
        or ""
    ).rstrip("/")


def _headers() -> Dict[str, str]:
    token = (
        os.getenv("FROLOGIX_INTERNAL_TOKEN")
        or os.getenv("CS_INTERNAL_TOKEN")
        or ""
    ).strip()
    if token:
        return {"X-Frologix-Internal-Token": token}
    return {}


def _sandbox_order_summary(*, order_number: str, **_: Any) -> Tuple[bool, Dict[str, Any]]:
    demo = _DEMO_ORDERS.get(order_number)
    if demo:
        data = dict(demo)
        data["sandbox"] = True
        return True, data
    return False, {
        "message": (
            f"[sandbox] 未调用真实 BFF。演示单号可用 DEMO20260001；"
            f"当前查询：{order_number}"
        ),
        "sandbox": True,
    }


def _live_order_summary(
    *,
    session_id: str,
    user_id: str,
    order_number: str,
) -> Tuple[bool, Dict[str, Any]]:
    base = _bff_base()
    if not base:
        # 未配 BFF 时与 sandbox 演示对齐，便于本地学习
        return _sandbox_order_summary(order_number=order_number)

    from frologix.security.tool_sandbox import tool_timeout_seconds

    url = f"{base}/api/internal/customer-service/agent-tools/order-summary"
    try:
        r = requests.get(
            url,
            params={
                "orderNumber": order_number,
                "userId": user_id,
                "sessionId": session_id,
            },
            headers=_headers(),
            timeout=tool_timeout_seconds(),
        )
        r.raise_for_status()
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else body
        if not isinstance(data, dict):
            return False, {"message": "订单查询无结果"}
        return bool(data.get("found")), data
    except Exception as exc:
        return False, {"message": f"订单查询暂不可用：{exc}"}


def lookup_order_summary(
    *,
    session_id: str,
    user_id: str,
    order_number: str,
) -> Tuple[bool, Dict[str, Any]]:
    from frologix.security.tool_sandbox import invoke

    return invoke(
        "order_summary",
        _live_order_summary,
        sandbox_fn=_sandbox_order_summary,
        kwargs={
            "session_id": session_id,
            "user_id": user_id,
            "order_number": order_number,
        },
    )


def _sandbox_recent_orders(*, limit: int = 3, **_: Any) -> List[Dict[str, Any]]:
    return [
        {
            "orderNumber": "DEMO20260001",
            "status": "配送中",
            "createdTime": "2026-08-01 10:00:00",
            "sandbox": True,
        }
    ][: max(1, limit)]


def _live_recent_orders(*, user_id: str, limit: int = 3) -> List[Dict[str, Any]]:
    if not user_id:
        return []
    base = _bff_base()
    if not base:
        return _sandbox_recent_orders(limit=limit)

    from frologix.security.tool_sandbox import tool_timeout_seconds

    url = f"{base}/api/internal/customer-service/agent-tools/recent-orders"
    try:
        r = requests.get(
            url,
            params={"userId": user_id, "limit": limit},
            headers=_headers(),
            timeout=tool_timeout_seconds(),
        )
        r.raise_for_status()
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else body
        return data if isinstance(data, list) else []
    except Exception:
        return []


def lookup_recent_orders(user_id: str, limit: int = 3) -> List[Dict[str, Any]]:
    from frologix.security.tool_sandbox import invoke

    return invoke(
        "recent_orders",
        _live_recent_orders,
        sandbox_fn=_sandbox_recent_orders,
        kwargs={"user_id": user_id, "limit": limit},
    )
