from __future__ import annotations

from typing import Any, Dict, Literal

from langgraph.graph import END, StateGraph

from frologix.agent import nodes
from frologix.agent.hitl import hitl_gate
from frologix.agent.rec_agent import rec_agent_retrieve
from frologix.agent.checkpointer import create_checkpointer
from frologix.agent.state import ConversationState
from frologix.usage.trace import traced

_checkpointer, _checkpointer_kind = create_checkpointer()
_compiled = None


def _route_after_guard(state: Dict[str, Any]) -> str:
    step = state.get("next_step") or "intent_sentiment"
    if step == "human_wait":
        return "human_wait"
    if step == "human_handoff":
        return "human_handoff"
    return "intent_sentiment"


def _route_after_intent(state: Dict[str, Any]) -> str:
    if state.get("next_step") == "human_handoff":
        return "human_handoff"
    return "router"


def _route_by_intent(state: Dict[str, Any]) -> Literal[
    "rec_agent", "tool_executor", "human_handoff", "draft_response"
]:
    intent = state.get("intent") or "faq"
    if state.get("needs_human"):
        return "human_handoff"
    if intent in ("order_query", "delivery"):
        return "tool_executor"
    if intent in ("faq", "chitchat"):
        return "rec_agent"
    if intent == "complaint":
        return "human_handoff"
    return "rec_agent"


def build_graph():
    graph = StateGraph(ConversationState)

    graph.add_node("entry_guard", traced("entry_guard")(nodes.entry_guard))
    graph.add_node("intent_sentiment", traced("intent_sentiment")(nodes.intent_sentiment))

    def router_node(state: Dict[str, Any]) -> Dict[str, Any]:
        return {"next_step": _route_by_intent(state)}

    graph.add_node("router", traced("router", "router")(router_node))
    graph.add_node("retrieve_knowledge", traced("retrieve_knowledge", "retrieval")(nodes.retrieve_knowledge))
    graph.add_node("rec_agent", traced("rec_agent", "rec_agent")(rec_agent_retrieve))
    graph.add_node("tool_executor", traced("tool_executor", "tool")(nodes.tool_executor))
    graph.add_node("draft_response", traced("draft_response", "response")(nodes.draft_response))
    graph.add_node("hitl_gate", traced("hitl_gate", "hitl")(hitl_gate))
    graph.add_node("human_handoff", traced("human_handoff", "handoff")(nodes.human_handoff))
    graph.add_node("human_wait", traced("human_wait", "handoff")(nodes.human_wait))
    graph.add_node("fallback", traced("fallback", "fallback")(nodes.fallback))

    graph.set_entry_point("entry_guard")

    graph.add_conditional_edges(
        "entry_guard",
        _route_after_guard,
        {
            "intent_sentiment": "intent_sentiment",
            "human_handoff": "human_handoff",
            "human_wait": "human_wait",
        },
    )
    graph.add_conditional_edges(
        "intent_sentiment",
        _route_after_intent,
        {"router": "router", "human_handoff": "human_handoff"},
    )
    graph.add_conditional_edges(
        "router",
        lambda s: s.get("next_step") or "retrieve_knowledge",
        {
            "rec_agent": "rec_agent",
            "retrieve_knowledge": "retrieve_knowledge",
            "tool_executor": "tool_executor",
            "human_handoff": "human_handoff",
            "draft_response": "draft_response",
        },
    )

    graph.add_conditional_edges(
        "rec_agent",
        lambda s: s.get("next_step") or "draft_response",
        {
            "draft_response": "draft_response",
            "human_handoff": "human_handoff",
        },
    )
    graph.add_edge("retrieve_knowledge", "draft_response")
    graph.add_conditional_edges(
        "tool_executor",
        lambda s: s.get("next_step") or "draft_response",
        {
            "draft_response": "draft_response",
            "human_handoff": "human_handoff",
            "retrieve_knowledge": "retrieve_knowledge",
        },
    )
    graph.add_edge("draft_response", "hitl_gate")
    graph.add_edge("hitl_gate", END)
    graph.add_edge("human_handoff", END)
    graph.add_edge("human_wait", END)
    graph.add_edge("fallback", END)

    return graph.compile(checkpointer=_checkpointer)


def get_agent_app():
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled
