"""
客服 Agent 订单工具：可选 HTTP 回调到业务 BFF；未配置时返回学习用演示数据。

Env:
  FROLOGIX_BFF_INTERNAL_URL / CS_BFF_BASE_URL
  FROLOGIX_INTERNAL_TOKEN / CS_INTERNAL_TOKEN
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


def _bff_base() -> str:
    return (
        os.getenv("FROLOGIX_BFF_INTERNAL_URL")
        or os.getenv("CS_BFF_BASE_URL")
        or os.getenv("FROSTCHAIN_BFF_INTERNAL_URL")
        or ""
    ).rstrip("/")


def _headers() -> Dict[str, str]:
    token = (
        os.getenv("FROLOGIX_INTERNAL_TOKEN")
        or os.getenv("CS_INTERNAL_TOKEN")
        or os.getenv("FROSTCHAIN_AI_INTERNAL_TOKEN")
        or ""
    ).strip()
    if token:
        return {"X-Frologix-Internal-Token": token, "X-Frostchain-Internal-Token": token}
    return {}


def lookup_order_summary(
    *,
    session_id: str,
    user_id: str,
    order_number: str,
) -> Tuple[bool, Dict[str, Any]]:
    base = _bff_base()
    if not base:
        demo = _DEMO_ORDERS.get(order_number)
        if demo:
            return True, dict(demo)
        return False, {
            "message": (
                f"未配置业务 BFF（FROLOGIX_BFF_INTERNAL_URL）。"
                f"演示单号可用 DEMO20260001；当前查询：{order_number}"
            )
        }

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
            timeout=float(os.getenv("CS_TOOL_TIMEOUT_SECONDS", "8")),
        )
        r.raise_for_status()
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else body
        if not isinstance(data, dict):
            return False, {"message": "订单查询无结果"}
        return bool(data.get("found")), data
    except Exception as exc:
        return False, {"message": f"订单查询暂不可用：{exc}"}


def lookup_recent_orders(user_id: str, limit: int = 3) -> List[Dict[str, Any]]:
    if not user_id:
        return []
    base = _bff_base()
    if not base:
        return [
            {
                "orderNumber": "DEMO20260001",
                "status": "配送中",
                "createdTime": "2026-08-01 10:00:00",
            }
        ][:limit]

    url = f"{base}/api/internal/customer-service/agent-tools/recent-orders"
    try:
        r = requests.get(
            url,
            params={"userId": user_id, "limit": limit},
            headers=_headers(),
            timeout=float(os.getenv("CS_TOOL_TIMEOUT_SECONDS", "8")),
        )
        r.raise_for_status()
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else body
        return data if isinstance(data, list) else []
    except Exception:
        return []
