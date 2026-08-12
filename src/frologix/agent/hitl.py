"""
Human-in-the-Loop：发送前 interrupt，由 BFF / Admin 复核后 resume。
"""

from __future__ import annotations

import os
from typing import Any, Dict

from langgraph.types import interrupt

from frologix.governance.review import resolve_human_review, requires_pre_send_interrupt


def hitl_gate(state: Dict[str, Any]) -> Dict[str, Any]:
    if state.get("needs_human") or state.get("next_step") == "human_handoff":
        return {}

    answer = (state.get("answer") or "").strip()
    if not answer:
        return {}

    policy_hits = list(state.get("policy_hits") or [])
    review = resolve_human_review(
        needs_human=bool(state.get("needs_human")),
        intent=state.get("intent"),
        confidence=float(state.get("confidence") or 0),
        sentiment=str(state.get("sentiment") or "neutral"),
        policy_hits=policy_hits,
        human_reason=state.get("human_reason"),
    )

    if not requires_pre_send_interrupt(review, state):
        return {"review": review, "hitl_pending": False}

    payload = {
        "type": "pre_send_approval",
        "sessionId": state.get("session_id"),
        "traceId": None,
        "draft": answer,
        "review": review,
        "intent": state.get("intent"),
        "confidence": state.get("confidence"),
        "policyHits": policy_hits,
    }
    resume_value = interrupt(payload)
    if not isinstance(resume_value, dict):
        resume_value = {"action": "approve", "content": str(resume_value or answer)}

    action = (resume_value.get("action") or "approve").lower()
    if action in ("reject", "escalate"):
        return {
            "needs_human": True,
            "human_reason": resume_value.get("reason") or "hitl_rejected",
            "answer": resume_value.get("content")
            or "已转接人工客服，请稍候。",
            "message_type": "text",
            "hitl_pending": False,
            "hitl_action": action,
            "review": review,
        }

    final = (resume_value.get("content") or resume_value.get("answer") or answer).strip()
    return {
        "answer": final or answer,
        "message_type": state.get("message_type") or "text",
        "hitl_pending": False,
        "hitl_resumed": True,
        "hitl_action": "approve",
        "review": review,
    }


def is_hitl_pre_send_enabled() -> bool:
    return os.getenv("CS_HITL_PRE_SEND_ENABLED", "true").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
