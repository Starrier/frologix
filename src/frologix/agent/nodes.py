from __future__ import annotations

from typing import Any, Dict

from frologix.agent.faq_retrieval import build_retrieval_query, hybrid_search
from frologix.agent.redis_faq import get_shared_retriever
from frologix.agent.response_llm import synthesize_response
from frologix.agent.text_normalize import normalize_user_text
from frologix.governance.policy_config import (
    human_keywords,
    match_sensitive,
)

_retriever = get_shared_retriever()


def entry_guard(state: Dict[str, Any]) -> Dict[str, Any]:
    raw = state.get("user_input") or ""
    text = normalize_user_text(raw)
    base: Dict[str, Any] = {"user_input": text}

    if (
        state.get("human_pending")
        or state.get("human_mode")
        or state.get("assigned_agent")
        or state.get("session_status") == "waiting"
    ):
        return {
            **base,
            "needs_human": True,
            "next_step": "human_wait",
            "answer": "您的问题已转接人工客服，请稍候，坐席将尽快回复。",
            "message_type": "text",
        }
    policy_hits: list[str] = list(state.get("policy_hits") or [])
    matched, pattern_hits = match_sensitive(text)
    if matched:
        policy_hits.extend(pattern_hits)
        policy_hits.append("sensitive_input")
        return {
            **base,
            "needs_human": True,
            "human_reason": "sensitive_input",
            "policy_hits": policy_hits,
            "next_step": "human_handoff",
        }
    if any(k in text for k in human_keywords()):
        policy_hits.append("user_request_human")
        return {
            **base,
            "needs_human": True,
            "human_reason": "user_request_human",
            "policy_hits": policy_hits,
            "next_step": "human_handoff",
        }
    return {
        **base,
        "next_step": "intent_sentiment",
        "clarify_count": state.get("clarify_count", 0),
        "policy_hits": policy_hits,
    }


def intent_sentiment(state: Dict[str, Any]) -> Dict[str, Any]:
    from frologix.agent.intent_llm import classify_intent

    text = state.get("user_input") or ""
    classified = classify_intent(
        text,
        conversation_context=state.get("conversation_context") or "",
    )
    intent = classified["intent"]
    confidence = float(classified["confidence"])
    sentiment = classified["sentiment"]

    updates: Dict[str, Any] = {
        "intent": intent,
        "confidence": confidence,
        "sentiment": sentiment,
        "next_step": "router",
    }
    policy_hits: list[str] = list(state.get("policy_hits") or [])
    if confidence < 0.5 or (sentiment == "negative" and intent == "complaint"):
        policy_hits.append("low_confidence_or_complaint")
        updates["needs_human"] = True
        updates["human_reason"] = "low_confidence_or_complaint"
        updates["policy_hits"] = policy_hits
        updates["next_step"] = "human_handoff"
    else:
        updates["policy_hits"] = policy_hits
    return updates


def retrieve_knowledge(state: Dict[str, Any]) -> Dict[str, Any]:
    min_score = float(state.get("min_score") or 0.35)
    query = build_retrieval_query(state)
    previews, q, a, score = hybrid_search(state, query, retriever=_retriever, top_k=5)
    if a and score >= min_score:
        return {
            "retrieved_docs": [f"Q: {q}\nA: {a}"],
            "retrieval_sources": previews,
            "answer": a,
            "confidence": max(float(state.get("confidence") or 0), score),
            "message_type": "text",
            "next_step": "draft_response",
        }
    clarify = int(state.get("clarify_count", 0)) + 1
    gap = {
        "query": query[:500],
        "intent": state.get("intent"),
        "knowledgeBaseId": state.get("knowledge_base_id") or "default",
        "sessionId": state.get("session_id"),
    }
    if clarify >= 2:
        return {
            "clarify_count": clarify,
            "needs_human": True,
            "human_reason": "no_kb_match_after_clarify",
            "next_step": "human_handoff",
            "retrieval_sources": previews,
            "knowledge_gap": gap,
        }
    return {
        "clarify_count": clarify,
        "answer": "抱歉，暂未找到准确说明。您可以换个说法，或回复「转人工」联系客服。",
        "message_type": "text",
        "retrieval_sources": previews,
        "knowledge_gap": gap,
        "next_step": "draft_response",
    }


def tool_executor(state: Dict[str, Any]) -> Dict[str, Any]:
    from frologix.agent.order_tools import (
        extract_order_number,
        lookup_order_summary,
        lookup_recent_orders,
        suggest_order_number,
        validate_order_number,
    )

    intent = state.get("intent")
    user_input = (state.get("user_input") or "").strip()
    session_id = state.get("session_id") or ""
    user_id = state.get("user_id") or ""

    if intent == "order_query":
        order_no = extract_order_number(user_input)
        if order_no:
            checked = validate_order_number(order_no)
            if checked.get("needs_clarify"):
                return {
                    "answer": str(checked.get("message") or "请核对订单号后重试。"),
                    "message_type": "text",
                    "tool_used": "order_validate",
                    "next_step": "draft_response",
                }
            order_no = str(checked.get("order_number") or order_no)
            ok, data = lookup_order_summary(
                session_id=session_id,
                user_id=user_id,
                order_number=order_no,
            )
            if ok and data.get("message"):
                return {
                    "answer": str(data["message"]),
                    "message_type": "text",
                    "tool_used": "order_summary",
                    "next_step": "draft_response",
                }
            if data.get("accessDenied"):
                return {
                    "needs_human": True,
                    "human_reason": "order_access_denied",
                    "answer": str(data.get("message") or "无法查询该订单，已为您转人工。"),
                    "message_type": "text",
                    "next_step": "human_handoff",
                }
            suggestion = suggest_order_number(order_no)
            if suggestion:
                return {
                    "answer": (
                        f"未查询到订单「{order_no}」。"
                        f"您是否指「{suggestion}」？请回复正确订单号。"
                    ),
                    "message_type": "text",
                    "tool_used": "order_clarify",
                    "next_step": "draft_response",
                }
            return {
                "answer": str(
                    data.get("message")
                    or f"未查询到订单「{order_no}」，请核对后重发或回复「转人工」。"
                ),
                "message_type": "text",
                "tool_used": "order_summary",
                "next_step": "draft_response",
            }
        recent = lookup_recent_orders(user_id, 3)
        if recent:
            lines = ["您最近的订单："]
            for item in recent:
                lines.append(
                    f"- {item.get('orderNumber')} {item.get('status')} "
                    f"（{item.get('createdTime', '')}）"
                )
            lines.append("如需某一单详情，请直接发送订单号。")
            return {
                "answer": "\n".join(lines),
                "message_type": "text",
                "tool_used": "recent_orders",
                "next_step": "draft_response",
            }
        return {
            "answer": "请提供订单号，或在「我的订单」中查看详情；如需人工协助请回复「转人工」。",
            "message_type": "text",
            "next_step": "draft_response",
        }
    if intent == "delivery":
        from frologix.security.tool_sandbox import invoke

        def _live_delivery(**_: Any) -> Dict[str, Any]:
            return {
                "message": "配送时效因区域而异，一般 2 小时内送达；具体以订单页物流信息为准。"
            }

        def _sandbox_delivery(**_: Any) -> Dict[str, Any]:
            return {
                "message": (
                    "[sandbox] 配送时效因区域而异，一般 2 小时内送达；"
                    "具体以订单页物流信息为准。"
                ),
                "sandbox": True,
            }

        payload = invoke(
            "delivery_hint",
            _live_delivery,
            sandbox_fn=_sandbox_delivery,
            kwargs={},
        )
        return {
            "answer": str(payload.get("message") or ""),
            "message_type": "text",
            "tool_used": "delivery_hint",
            "next_step": "draft_response",
        }
    return {"next_step": "retrieve_knowledge"}


def draft_response(state: Dict[str, Any]) -> Dict[str, Any]:
    answer = state.get("answer")
    if not answer:
        if state.get("intent") == "chitchat":
            answer = "您好，我是智能客服，可为您解答下单、配送、常见问题。请问有什么可以帮您？"
        else:
            answer = "收到，我会尽力为您解答。"
    answer = synthesize_response(state, answer)
    return {
        "answer": answer,
        "message_type": state.get("message_type") or "text",
        "next_step": "hitl_gate",
    }


def human_handoff(state: Dict[str, Any]) -> Dict[str, Any]:
    reason = state.get("human_reason") or "manual_escalation"
    return {
        "needs_human": True,
        "human_reason": reason,
        "answer": state.get("answer")
        or "正在为您转接人工客服，您也可扫码添加微信获取帮助。",
        "message_type": "handoff_wechat",
        "next_step": "end",
    }


def human_wait(state: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "answer": state.get("answer")
        or "人工客服处理中，请稍候。",
        "message_type": "text",
        "next_step": "end",
    }


def fallback(state: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "answer": "系统繁忙，请稍后重试或回复「转人工」。",
        "message_type": "text",
        "error": state.get("error"),
        "next_step": "end",
    }
