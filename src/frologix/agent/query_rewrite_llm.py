"""可选 LLM 检索 query 改写（首轮 rec_agent 前）。"""

from __future__ import annotations

import json
import os
import re
from typing import Optional


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def _extract_json_object(raw: str) -> Optional[dict]:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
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


_SYSTEM = """你是客服知识库检索助手。根据对话与用户最新问题，输出严格 JSON（无 markdown）：
{"query":"用于 FAQ 向量检索的简短中文问句，≤80字"}
要求：保留核心实体（订单号、商品、政策名）；不要编造；可合并上文省略的主语；可纠正明显错别字，但不要改动订单号中的字母与数字。"""


def rewrite_retrieval_query(
    query: str,
    conversation_context: str = "",
    intent: str | None = None,
) -> str:
    base = (query or "").strip()
    if not base:
        return base
    if not _env_flag("CS_REC_AGENT_LLM_REWRITE", False):
        return base
    try:
        from frologix.llm.client import LocalInferenceClient, is_inference_enabled
    except Exception:
        return base
    if not is_inference_enabled():
        return base

    user_block = base
    if conversation_context:
        user_block = f"对话摘要：\n{conversation_context[-400:]}\n\n用户最新：{base}"
    if intent:
        user_block += f"\n意图：{intent}"

    client = LocalInferenceClient()
    try:
        result = client.chat(
            [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": user_block},
            ],
            temperature=0.1,
            max_tokens=120,
        )
        parsed = _extract_json_object(result.get("content") or "")
        rewritten = (parsed or {}).get("query") if parsed else None
        if isinstance(rewritten, str) and len(rewritten.strip()) >= 2:
            return rewritten.strip()[:80]
    except Exception:
        return base
    return base
