from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from frologix.usage.trace import begin_trace, end_trace, estimate_tokens, get_spans
from frologix.agent.graph import _checkpointer_kind, get_agent_app
from frologix.agent.redis_faq import get_shared_retriever
from frologix.governance.audit import build_audit_record
from frologix.governance.data_scope import validate_request_scope
from frologix.governance.review import resolve_human_review

_faq_probe = get_shared_retriever()


def _conversation_context_from_history(
    history: Any, *, max_turns: int = 6, max_chars: int = 800
) -> str:
    if not isinstance(history, list) or not history:
        return ""
    items = history[-max_turns:]
    parts: List[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        role = (item.get("role") or "user").strip().lower()
        content = (item.get("content") or "").strip()
        if not content:
            continue
        label = "用户" if role == "user" else "助手"
        parts.append(f"{label}: {content}")
    text = "\n".join(parts)
    if len(text) > max_chars:
        return text[-max_chars:]
    return text


def _build_usage(
    user_input: str,
    answer: str,
    latency_ms: int,
    spans: List[Dict[str, Any]],
) -> Dict[str, Any]:
    prompt_tokens = estimate_tokens(user_input)
    completion_tokens = estimate_tokens(answer)
    return {
        "promptTokens": prompt_tokens,
        "completionTokens": completion_tokens,
        "totalTokens": prompt_tokens + completion_tokens,
        "estimated": True,
        "latencyMs": latency_ms,
        "modelName": "langgraph-cs-agent",
    }


def _extract_interrupt_payload(snap: Any) -> Optional[Dict[str, Any]]:
    if snap is None:
        return None
    interrupts = getattr(snap, "interrupts", None) or ()
    if not interrupts:
        tasks = getattr(snap, "tasks", None) or ()
        for task in tasks:
            intr = getattr(task, "interrupts", None) or ()
            if intr:
                interrupts = intr
                break
    if not interrupts:
        return None
    first = interrupts[0]
    value = getattr(first, "value", first)
    if isinstance(value, dict):
        return value
    return {"type": "pre_send_approval", "draft": str(value)}


def _assemble_response(
    *,
    trace_id: str,
    data_scope_meta: Dict[str, Any],
    user_input: str,
    result: Dict[str, Any],
    usage: Dict[str, Any],
    spans: List[Dict[str, Any]],
    error: str | None = None,
    hitl_pending: bool = False,
    hitl_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    policy_hits = list(result.get("policy_hits") or [])
    review = result.get("review") or resolve_human_review(
        needs_human=bool(result.get("needs_human")),
        intent=result.get("intent"),
        confidence=float(result.get("confidence") or 0),
        sentiment=str(result.get("sentiment") or "neutral"),
        policy_hits=policy_hits,
        human_reason=result.get("human_reason"),
    )
    audit = build_audit_record(
        trace_id=trace_id,
        session_id=data_scope_meta["sessionId"],
        user_id=data_scope_meta["userId"],
        actor_user_id=data_scope_meta["actorUserId"],
        data_scope=data_scope_meta,
        user_input=user_input,
        result={
            "content": result.get("answer") or "",
            "intent": result.get("intent"),
            "confidence": result.get("confidence"),
            "needsHuman": result.get("needs_human"),
            "humanReason": result.get("human_reason"),
            "hitlPending": hitl_pending,
        },
        policy_hits=policy_hits,
        review=review,
        flow_spans=spans,
        error=error,
    )
    answer = result.get("answer") or ""
    draft = (hitl_payload or {}).get("draft") or answer
    return {
        "content": draft if hitl_pending else answer,
        "type": result.get("message_type") or "text",
        "needsHuman": bool(result.get("needs_human")),
        "humanReason": result.get("human_reason"),
        "intent": result.get("intent"),
        "confidence": float(result.get("confidence") or 0),
        "sentiment": result.get("sentiment"),
        "retrievedDocs": result.get("retrieved_docs") or [],
        "retrievalSources": result.get("retrieval_sources") or [],
        "knowledgeGap": result.get("knowledge_gap"),
        "clarifyCount": int(result.get("clarify_count") or 0),
        "recAgentRounds": result.get("rec_agent_rounds"),
        "agentEngine": "langgraph",
        "traceId": trace_id,
        "usage": usage,
        "flowSpans": spans,
        "policyHits": policy_hits,
        "review": review,
        "audit": audit,
        "dataScope": data_scope_meta,
        "error": error,
        "hitlPending": hitl_pending,
        "hitlPayload": hitl_payload,
    }


def _invoke_graph(
    app: Any,
    state_in: Dict[str, Any],
    config: Dict[str, Any],
) -> tuple[Dict[str, Any], bool, Optional[Dict[str, Any]]]:
    """返回 (state_values, hitl_pending, hitl_payload)。"""
    app.invoke(state_in, config)
    snap = app.get_state(config)
    hitl_payload = _extract_interrupt_payload(snap)
    if hitl_payload is not None:
        values = dict(snap.values) if snap and snap.values else {}
        return values, True, hitl_payload
    values = dict(snap.values) if snap and snap.values else {}
    return values, False, None


def run_agent_turn(payload: Dict[str, Any]) -> Dict[str, Any]:
    kb_id, data_scope_meta = validate_request_scope(payload)
    session_id = data_scope_meta["sessionId"]
    user_input = (payload.get("message") or payload.get("userInput") or "").strip()
    trace_id = begin_trace(payload.get("traceId") or payload.get("trace_id"))
    app = get_agent_app()
    started = time.perf_counter()

    state_in: Dict[str, Any] = {
        "session_id": session_id,
        "user_id": data_scope_meta["userId"],
        "user_input": user_input,
        "knowledge_base_id": kb_id,
        "min_score": float(payload.get("minScore") or payload.get("min_score") or 0.35),
        "session_status": payload.get("sessionStatus") or "active",
        "human_pending": bool(payload.get("humanPending") or payload.get("human_pending")),
        "assigned_agent": payload.get("assignedAgent") or payload.get("assigned_agent") or "",
        "human_mode": bool(
            payload.get("humanMode")
            or payload.get("human_mode")
            or payload.get("humanPending")
            or payload.get("human_pending")
            or payload.get("assignedAgent")
            or payload.get("assigned_agent")
            or (payload.get("sessionStatus") or payload.get("session_status")) == "waiting"
        ),
        "messages": [HumanMessage(content=user_input)],
        "clarify_count": int(payload.get("clarifyCount") or 0),
        "conversation_context": _conversation_context_from_history(payload.get("history")),
        "policy_hits": [],
    }

    config = {"configurable": {"thread_id": session_id}}
    try:
        result, hitl_pending, hitl_payload = _invoke_graph(app, state_in, config)
        if hitl_payload is not None:
            hitl_payload = dict(hitl_payload)
            hitl_payload["traceId"] = trace_id
        latency_ms = int((time.perf_counter() - started) * 1000)
        spans = get_spans()
        draft = (hitl_payload or {}).get("draft") or result.get("answer") or ""
        usage = _build_usage(user_input, draft, latency_ms, spans)
        return _assemble_response(
            trace_id=trace_id,
            data_scope_meta=data_scope_meta,
            user_input=user_input,
            result=result,
            usage=usage,
            spans=spans,
            hitl_pending=hitl_pending,
            hitl_payload=hitl_payload,
        )
    except Exception as e:
        latency_ms = int((time.perf_counter() - started) * 1000)
        spans = get_spans()
        usage = _build_usage(user_input, "", latency_ms, spans)
        fallback_result = {
            "answer": "智能客服暂时不可用，请稍后重试或回复「转人工」。",
            "message_type": "text",
            "needs_human": False,
            "intent": None,
            "confidence": 0,
            "policy_hits": [],
        }
        return _assemble_response(
            trace_id=trace_id,
            data_scope_meta=data_scope_meta,
            user_input=user_input,
            result=fallback_result,
            usage=usage,
            spans=spans,
            error=str(e),
        )
    finally:
        end_trace()


def resume_agent_turn(payload: Dict[str, Any]) -> Dict[str, Any]:
    """HITL 复核后恢复图执行。Body: sessionId, traceId, action(approve|reject), content?"""
    session_id = (payload.get("sessionId") or payload.get("session_id") or "").strip()
    if not session_id:
        raise ValueError("sessionId 必填")
    trace_id = begin_trace(payload.get("traceId") or payload.get("trace_id"))
    action = (payload.get("action") or "approve").strip().lower()
    content = payload.get("content") or payload.get("message") or ""
    app = get_agent_app()
    config = {"configurable": {"thread_id": session_id}}
    started = time.perf_counter()
    resume_body = {
        "action": action,
        "content": content,
        "reason": payload.get("reason"),
        "reviewerId": payload.get("reviewerId") or payload.get("reviewer_id"),
    }
    try:
        result, hitl_pending, hitl_payload = _invoke_graph(
            app, Command(resume=resume_body), config
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        spans = get_spans()
        answer = result.get("answer") or content or ""
        usage = _build_usage("", answer, latency_ms, spans)
        data_scope_meta = {
            "sessionId": session_id,
            "userId": payload.get("userId") or payload.get("user_id") or "",
            "actorUserId": payload.get("reviewerId") or "",
            "dataScope": "resume",
        }
        return _assemble_response(
            trace_id=trace_id,
            data_scope_meta=data_scope_meta,
            user_input="",
            result=result,
            usage=usage,
            spans=spans,
            hitl_pending=hitl_pending,
            hitl_payload=hitl_payload,
        )
    finally:
        end_trace()


def agent_health() -> Dict[str, Any]:
    redis_ok = _faq_probe.ping()
    inference_ok = False
    try:
        from frologix.llm.client import is_inference_enabled

        inference_ok = is_inference_enabled()
    except Exception:
        inference_ok = False
    embedding_meta: Dict[str, Any] = {}
    try:
        from frologix.embedding.provider import get_embedding_meta

        embedding_meta = get_embedding_meta()
    except Exception:
        embedding_meta = {"provider": "unknown"}
    sandbox_on = True
    try:
        from frologix.security.tool_sandbox import is_sandbox_mode

        sandbox_on = is_sandbox_mode()
    except Exception:
        sandbox_on = True
    return {
        "engine": "langgraph",
        "checkpointer": _checkpointer_kind,
        "redisFaq": redis_ok,
        "embedding": embedding_meta,
        "inferenceEnabled": inference_ok,
        "recAgent": True,
        "hitlPreSend": True,
        "agentSandbox": sandbox_on,
        "nodes": [
            "entry_guard",
            "intent_sentiment",
            "router",
            "rec_agent",
            "retrieve_knowledge",
            "tool_executor",
            "draft_response",
            "hitl_gate",
            "human_handoff",
        ],
    }
