from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Optional

INTENT_LABELS = (
    "order_query",
    "delivery",
    "complaint",
    "faq",
    "chitchat",
)

_SYSTEM_PROMPT = """你是客服意图分类器。根据用户最新一句话（可参考对话上下文）输出严格 JSON，不要 markdown：
{"intent":"order_query|delivery|complaint|faq|chitchat","confidence":0.0-1.0,"sentiment":"neutral|negative|positive"}
intent 含义：order_query 订单/下单；delivery 配送物流；complaint 退款投诉；faq 咨询类问题；chitchat 闲聊。
若最新一句是指代上文（如「那个单呢」「物流呢」），结合上下文判定意图；不要编造用户未提及的实体。"""


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def classify_intent_rules(text: str) -> Dict[str, Any]:
    """规则意图（与历史 intent_sentiment 节点一致）。"""
    lowered = (text or "").lower()
    intent = "chitchat"
    confidence = 0.6
    sentiment = "neutral"

    negative_keywords = ["差劲", "垃圾", "骗人", "愤怒", "太差"]

    if any(w in lowered for w in ["订单", "下单", "购买"]):
        intent = "order_query"
        confidence = 0.85
    elif any(w in lowered for w in ["配送", "物流", "发货", "到货"]):
        intent = "delivery"
        confidence = 0.85
    elif any(w in lowered for w in ["退款", "退货", "投诉"]):
        intent = "complaint"
        confidence = 0.8
    elif "?" in lowered or "？" in lowered or any(w in lowered for w in ["什么", "如何", "怎么", "吗"]):
        intent = "faq"
        confidence = 0.75

    if any(w in lowered for w in negative_keywords):
        sentiment = "negative"
        if intent == "complaint":
            confidence = 0.9

    return {"intent": intent, "confidence": confidence, "sentiment": sentiment}


def _extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[^{}]*\}", text, re.S)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _normalize_llm_result(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    intent = str(obj.get("intent") or "").strip()
    if intent not in INTENT_LABELS:
        return None
    try:
        confidence = float(obj.get("confidence", 0.6))
    except (TypeError, ValueError):
        confidence = 0.6
    confidence = max(0.0, min(1.0, confidence))
    sentiment = str(obj.get("sentiment") or "neutral").strip().lower()
    if sentiment not in ("neutral", "negative", "positive"):
        sentiment = "neutral"
    return {"intent": intent, "confidence": confidence, "sentiment": sentiment}


def _classify_with_llm(
    text: str, conversation_context: str = ""
) -> Optional[Dict[str, Any]]:
    try:
        from frologix.llm.client import LocalInferenceClient, is_inference_enabled
    except Exception:
        return None
    if not is_inference_enabled():
        return None
    client = LocalInferenceClient()
    user_block = (text or "").strip()
    ctx = (conversation_context or "").strip()
    if ctx:
        user_block = f"对话摘要：\n{ctx[-400:]}\n\n用户最新：{user_block}"
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_block},
    ]
    try:
        result = client.chat(messages, temperature=0.1, max_tokens=120)
        parsed = _extract_json_object(result.get("content") or "")
        if parsed:
            return _normalize_llm_result(parsed)
    except Exception:
        return None
    return None


def classify_intent(text: str, conversation_context: str = "") -> Dict[str, Any]:
    """LLM 意图（可选，可带多轮上下文）+ 规则回退。"""
    if _env_flag("CS_INTENT_LLM_ENABLED", False):
        llm = _classify_with_llm(text, conversation_context=conversation_context)
        if llm:
            return llm
    return classify_intent_rules(text)
