"""
数据权限边界：校验 BFF 传入的会话上下文，限制知识库与跨用户访问。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple

_KB_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def validate_request_scope(payload: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """
    返回 (knowledge_base_id, data_scope 元数据)。
    非法字段抛出 ValueError。
    """
    session_id = (payload.get("sessionId") or payload.get("session_id") or "").strip()
    if not session_id:
        raise ValueError("sessionId 必填")

    user_id = (payload.get("userId") or payload.get("user_id") or "").strip()
    actor_user_id = (
        payload.get("actorUserId") or payload.get("actor_user_id") or user_id
    ).strip()

    kb = (payload.get("knowledgeBaseId") or payload.get("knowledge_base_id") or "default").strip()
    if not _KB_PATTERN.match(kb):
        raise ValueError("knowledgeBaseId 非法")

    scope = {
        "sessionId": session_id,
        "userId": user_id,
        "actorUserId": actor_user_id,
        "knowledgeBaseId": kb,
        "dataScope": "session_bound",
        "allowedStores": [f"memory:faq:{kb}", f"redis:cs:faq:{kb}"],
        "piiInLogs": False,
    }
    return kb, scope
