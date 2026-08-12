"""
合规留痕：生成可检查的审计载荷（由 BFF 落库 cs_ai_audit_record）。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _sha256_prefix(text: str, length: int = 16) -> str:
    if not text:
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def build_audit_record(
    *,
    trace_id: str,
    session_id: str,
    user_id: str,
    actor_user_id: str,
    data_scope: Dict[str, Any],
    user_input: str,
    result: Dict[str, Any],
    policy_hits: List[str],
    review: Dict[str, Any],
    flow_spans: List[Dict[str, Any]],
    error: Optional[str] = None,
) -> Dict[str, Any]:
    intent = result.get("intent")
    confidence = float(result.get("confidence") or 0)
    needs_human = bool(result.get("needsHuman"))
    content = str(result.get("content") or "")

    if error:
        decision_type = "error"
    elif needs_human:
        decision_type = "handoff"
    elif policy_hits:
        decision_type = "policy_blocked"
    else:
        decision_type = "auto_reply"

    from frologix.governance.review import requires_pre_send_interrupt

    pre_send = requires_pre_send_interrupt(review, {
        "needs_human": needs_human,
        "intent": intent,
        "confidence": confidence,
        "policy_hits": policy_hits,
        "human_reason": result.get("humanReason"),
    })

    review_status = "pending" if review.get("required") else "none"
    if needs_human:
        review_status = "escalated"
    if result.get("hitlPending"):
        review_status = "pending_send"
    elif pre_send and not needs_human:
        review_status = "pending_send"

    return {
        "traceId": trace_id,
        "sessionId": session_id,
        "userId": user_id,
        "actorUserId": actor_user_id,
        "source": "cs_agent",
        "decisionType": decision_type,
        "intent": intent,
        "confidence": confidence,
        "needsHuman": needs_human,
        "humanReason": result.get("humanReason"),
        "reviewStatus": review_status,
        "review": review,
        "policyHits": policy_hits,
        "dataScope": data_scope.get("dataScope"),
        "allowedStores": data_scope.get("allowedStores"),
        "inputHash": _sha256_prefix(user_input),
        "inputPreview": _truncate(user_input, 500),
        "outputPreview": _truncate(content, 500),
        "inputLength": len(user_input or ""),
        "outputLength": len(content),
        "flowSpanCount": len(flow_spans or []),
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "inspectable": True,
        "error": error,
        "payloadVersion": "1",
    }


def audit_json(audit: Dict[str, Any]) -> str:
    return json.dumps(audit, ensure_ascii=False)


def _truncate(text: str, max_len: int) -> str:
    t = (text or "").strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 3] + "..."
