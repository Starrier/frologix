"""
RecAgent：多轮检索增强（Retrieve → 评估 → 改写 query → 再检索），最多 max_rounds 轮。
支持会话 history、混合 TopK、rerank、Golden 加权、知识缺口标记。
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

from frologix.agent.faq_hybrid import merge_source_rows
from frologix.agent.faq_retrieval import (
    build_retrieval_query,
    hybrid_search,
    source_preview_rows,
)
from frologix.agent.grounded_gate import apply_grounded_block, should_block_auto_reply
from frologix.agent.query_rewrite_llm import rewrite_retrieval_query
from frologix.agent.redis_faq import get_shared_retriever

_retriever = get_shared_retriever()
_MAX_ROUNDS = int(os.getenv("CS_REC_AGENT_MAX_ROUNDS", "3"))
_TOP_K = int(os.getenv("CS_REC_AGENT_TOP_K", "5"))


def _refine_query(query: str, intent: str | None, round_idx: int) -> str:
    q = (query or "").strip()
    if round_idx <= 0 or not q:
        return q
    extras: List[str] = []
    if intent == "order_query":
        extras.append("订单")
    elif intent == "delivery":
        extras.append("配送 时效")
    elif intent == "faq":
        extras.append("怎么 如何")
    if round_idx == 1:
        extras.append("说明")
    refined = f"{q} {' '.join(extras)}".strip()
    return refined[:200]


def _knowledge_gap_payload(state: Dict[str, Any], query: str) -> Dict[str, Any]:
    return {
        "query": query[:500],
        "intent": state.get("intent"),
        "knowledgeBaseId": state.get("knowledge_base_id") or "default",
        "sessionId": state.get("session_id"),
    }


def rec_agent_retrieve(state: Dict[str, Any]) -> Dict[str, Any]:
    min_score = float(state.get("min_score") or 0.35)
    intent = state.get("intent") or "faq"
    base_query = build_retrieval_query(state)
    base_query = rewrite_retrieval_query(
        base_query,
        state.get("conversation_context") or "",
        intent,
    )

    best: Tuple[str, str, float] = ("", "", 0.0)
    docs: List[str] = []
    queries_tried: List[str] = []
    all_sources: List[Dict[str, Any]] = []

    for i in range(max(1, _MAX_ROUNDS)):
        query = _refine_query(base_query, intent, i)
        queries_tried.append(query)
        previews, q, a, score = hybrid_search(
            state, query, retriever=_retriever, top_k=_TOP_K
        )
        all_sources = merge_source_rows(all_sources, previews)
        if a and score >= best[2]:
            best = (q or query, a, score)
            docs.append(f"[round={i + 1} score={score:.2f}] Q: {q}\nA: {a}")
        if best[2] >= max(min_score, 0.55):
            break

    source_out = all_sources[:_TOP_K]

    if best[1]:
        candidate = {
            **state,
            "retrieved_docs": docs,
            "retrieval_sources": source_out,
            "answer": best[1],
            "confidence": max(float(state.get("confidence") or 0), best[2]),
            "message_type": "text",
            "rec_agent_rounds": len(queries_tried),
            "rec_agent_queries": queries_tried,
            "next_step": "draft_response",
        }
        if should_block_auto_reply(candidate):
            blocked = apply_grounded_block(state, base_query)
            blocked["retrieval_sources"] = source_out
            blocked["rec_agent_rounds"] = len(queries_tried)
            blocked["rec_agent_queries"] = queries_tried
            return blocked
        return candidate

    clarify = int(state.get("clarify_count", 0)) + 1
    gap = _knowledge_gap_payload(state, base_query)
    if clarify >= 2:
        return {
            "clarify_count": clarify,
            "needs_human": True,
            "human_reason": "no_kb_match_after_clarify",
            "next_step": "human_handoff",
            "rec_agent_rounds": len(queries_tried),
            "retrieval_sources": source_out,
            "knowledge_gap": gap,
        }
    return {
        "clarify_count": clarify,
        "answer": "抱歉，暂未找到准确说明。您可以换个说法，或回复「转人工」联系客服。",
        "message_type": "text",
        "rec_agent_rounds": len(queries_tried),
        "retrieval_sources": source_out,
        "knowledge_gap": gap,
        "next_step": "draft_response",
    }
