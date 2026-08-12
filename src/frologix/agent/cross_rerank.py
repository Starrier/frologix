"""二阶段交叉重排：query 与「问+答」独立向量相似度，与混合分融合。"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from frologix.embedding.provider import cosine_similarity, embed_text as embed


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def cross_rerank_hits(
    hits: List[Dict[str, Any]],
    query: str,
    *,
    dimension: int = 256,
    blend: float = 0.4,
) -> List[Dict[str, Any]]:
    if not hits or not _env_flag("CS_REC_AGENT_CROSS_RERANK", True):
        return hits
    q = (query or "").strip()
    if not q:
        return hits
    q_vec = embed(q, dimension)
    scored: List[Dict[str, Any]] = []
    for h in hits:
        text = f"{h.get('question') or ''} {h.get('answer') or ''}".strip()[:500]
        cross = cosine_similarity(q_vec, embed(text, dimension)) if text else 0.0
        base = float(h.get("score") or 0)
        row = dict(h)
        row["crossScore"] = round(cross, 4)
        row["score"] = round((1.0 - blend) * base + blend * cross, 4)
        scored.append(row)
    return sorted(scored, key=lambda x: float(x.get("score") or 0), reverse=True)


def merge_faq_chunk_hits(hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """同一 faqId 多分块命中时保留最高分，答案优先用 fullAnswer。"""
    by_faq: Dict[Any, Dict[str, Any]] = {}
    passthrough: List[Dict[str, Any]] = []
    for h in hits:
        faq_id = h.get("faqId")
        if faq_id is None:
            passthrough.append(h)
            continue
        full = h.get("fullAnswer") or h.get("answer")
        prev = by_faq.get(faq_id)
        score = float(h.get("score") or 0)
        if prev is None or score > float(prev.get("score") or 0):
            row = dict(h)
            if full:
                row["answer"] = full
            by_faq[faq_id] = row
    merged = sorted(by_faq.values(), key=lambda x: float(x.get("score") or 0), reverse=True)
    return merged + passthrough
