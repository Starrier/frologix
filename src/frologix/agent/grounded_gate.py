"""Grounded 拒答：无达标检索来源时不应自动回复。"""

from __future__ import annotations

import os
from typing import Any, Dict, List


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def grounded_enabled() -> bool:
    return _env_flag("CS_RAG_GROUNDED_ENABLED", True)


def grounded_min_score(state: Dict[str, Any]) -> float:
    raw = os.environ.get("CS_RAG_GROUNDED_MIN_SCORE")
    if raw is not None:
        try:
            return float(raw)
        except ValueError:
            pass
    return float(state.get("min_score") or 0.35)


def top_source_score(sources: List[Dict[str, Any]]) -> float:
    best = 0.0
    for s in sources or []:
        try:
            best = max(best, float(s.get("score") or 0))
        except (TypeError, ValueError):
            continue
    return best


def should_block_auto_reply(state: Dict[str, Any]) -> bool:
    if not grounded_enabled():
        return False
    if state.get("needs_human"):
        return False
    sources = state.get("retrieval_sources") or []
    if not sources:
        return True
    return top_source_score(sources) < grounded_min_score(state)


def apply_grounded_block(state: Dict[str, Any], query: str) -> Dict[str, Any]:
    """未 grounded 时返回澄清或转人工，不沿用 FAQ 草稿答案。"""
    clarify = int(state.get("clarify_count", 0)) + 1
    gap = {
        "query": (query or state.get("user_input") or "")[:500],
        "intent": state.get("intent"),
        "knowledgeBaseId": state.get("knowledge_base_id") or "default",
        "sessionId": state.get("session_id"),
        "reason": "grounded_block",
    }
    policy_hits = list(state.get("policy_hits") or [])
    policy_hits.append("grounded_block")
    if clarify >= 2:
        return {
            "clarify_count": clarify,
            "needs_human": True,
            "human_reason": "no_grounded_source",
            "policy_hits": policy_hits,
            "knowledge_gap": gap,
            "answer": None,
            "next_step": "human_handoff",
        }
    return {
        "clarify_count": clarify,
        "policy_hits": policy_hits,
        "knowledge_gap": gap,
        "answer": "抱歉，暂未在知识库中找到可靠依据。您可以换个说法描述，或回复「转人工」。",
        "message_type": "text",
        "next_step": "draft_response",
    }
