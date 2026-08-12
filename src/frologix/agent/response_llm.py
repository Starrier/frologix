"""
可选 LLM 润色/生成回复（CS_LLM_RESPONSE_ENABLED=true 且本地推理可用）。
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional


def _enabled() -> bool:
    return os.getenv("CS_LLM_RESPONSE_ENABLED", "false").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def synthesize_response(state: Dict[str, Any], draft: str) -> str:
    """在已有草稿（FAQ/工具）基础上生成自然语言回复；失败则返回草稿。"""
    if not _enabled() or not (draft or "").strip():
        return draft or ""
    try:
        from frologix.llm.client import LocalInferenceClient, is_inference_enabled
    except Exception:
        return draft
    if not is_inference_enabled():
        return draft

    user_input = (state.get("user_input") or "").strip()
    intent = state.get("intent") or "faq"
    docs = state.get("retrieved_docs") or []
    context = "\n\n".join(str(d) for d in docs[:3])
    system = (
        "你是 Frologix 智能客服助手。仅根据提供的知识库片段回答，"
        "不要编造订单号/价格/政策。无法确定时提示用户转人工。"
        "回答简洁专业，不超过 200 字。"
    )
    user_prompt = (
        f"用户问题：{user_input}\n"
        f"意图：{intent}\n"
        f"参考知识：\n{context or '（无）'}\n"
        f"草稿回复：{draft}\n"
        "请输出最终回复正文，不要 JSON。"
    )
    try:
        client = LocalInferenceClient()
        out = client.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=400,
        )
        content = (out.get("content") or "").strip()
        return content if content else draft
    except Exception:
        return draft
