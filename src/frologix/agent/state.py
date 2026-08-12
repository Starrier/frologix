from __future__ import annotations

from typing import Annotated, List, Literal, Optional, TypedDict

from langgraph.graph.message import add_messages


class ConversationState(TypedDict, total=False):
    session_id: str
    user_id: str
    user_input: str
    knowledge_base_id: str
    min_score: float
    session_status: str
    human_pending: bool
    assigned_agent: Optional[str]
    human_mode: bool

    messages: Annotated[list, add_messages]

    intent: Optional[str]
    confidence: float
    sentiment: Literal["positive", "neutral", "negative"]

    conversation_context: str
    retrieved_docs: List[str]
    retrieval_sources: List[dict]
    knowledge_gap: dict
    answer: Optional[str]
    message_type: str

    needs_human: bool
    human_reason: Optional[str]
    clarify_count: int
    policy_hits: List[str]

    next_step: str
    error: Optional[str]
