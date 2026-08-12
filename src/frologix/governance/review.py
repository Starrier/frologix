"""
人工复核与责任分工：根据意图、置信度、策略命中决定复核等级与角色。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def resolve_human_review(
    *,
    needs_human: bool,
    intent: Optional[str],
    confidence: float,
    sentiment: str,
    policy_hits: List[str],
    human_reason: Optional[str],
) -> Dict[str, Any]:
    """
    reviewLevel:
      - none: 自动放行，无需复核
      - spot_check: AI 已回复，建议抽检（质检/班组长）
      - mandatory: 必须先人工确认或已转人工
      - human_only: 仅人工处理（waiting / 已分配坐席）
    assigneeRole: cs_agent | cs_supervisor | qa_inspector
    """
    hits = policy_hits or []
    if needs_human or human_reason:
        return {
            "required": True,
            "level": "mandatory",
            "reason": human_reason or "needs_human",
            "assigneeRole": "cs_agent",
            "responsibility": "human_agent",
        }
    if intent == "complaint" or sentiment == "negative":
        return {
            "required": True,
            "level": "mandatory",
            "reason": "complaint_or_negative_sentiment",
            "assigneeRole": "cs_supervisor",
            "responsibility": "human_supervisor",
        }
    if hits:
        return {
            "required": True,
            "level": "mandatory",
            "reason": "policy_hit:" + ",".join(hits[:3]),
            "assigneeRole": "cs_supervisor",
            "responsibility": "human_supervisor",
        }
    if confidence < 0.65:
        return {
            "required": True,
            "level": "spot_check",
            "reason": "low_confidence",
            "assigneeRole": "qa_inspector",
            "responsibility": "ai_with_qa",
        }
    if confidence < 0.8 and intent in ("order_query", "delivery"):
        return {
            "required": True,
            "level": "spot_check",
            "reason": "transactional_intent",
            "assigneeRole": "qa_inspector",
            "responsibility": "ai_with_qa",
        }
    return {
        "required": False,
        "level": "none",
        "reason": None,
        "assigneeRole": None,
        "responsibility": "ai_autonomous",
    }


def requires_pre_send_interrupt(review: Dict[str, Any], state: Dict[str, Any]) -> bool:
    """
    发送前 LangGraph interrupt：对需抽检/策略命中的自动回复拦截，等待坐席批准。
    """
    import os

    # 学习仓库默认关闭发送前 interrupt，避免 CLI/单测卡住
    if os.getenv("CS_HITL_PRE_SEND_ENABLED", "false").lower() not in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return False
    if state.get("needs_human") or state.get("human_mode") or state.get("human_pending"):
        return False
    level = (review.get("level") or "none").lower()
    if level == "mandatory" and not state.get("needs_human"):
        # 非转人工的 mandatory（如 policy_hit）需先发后审 → 发送前拦截
        return True
    if level == "spot_check":
        conf = float(state.get("confidence") or 0)
        if conf < 0.72:
            return True
        if state.get("policy_hits"):
            return True
    return False
