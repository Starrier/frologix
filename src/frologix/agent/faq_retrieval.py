"""共享 FAQ 混合检索：上下文 query、TopK、rerank、来源预览。"""

from __future__ import annotations

from typing import Any, Dict, List

import os

from frologix.agent.cross_rerank import cross_rerank_hits, merge_faq_chunk_hits
from frologix.agent.faq_hybrid import merge_source_rows
from frologix.agent.faq_rerank import pick_best, rerank_hits
from frologix.agent.redis_faq import RedisFaqRetriever

_DEFAULT_RETRIEVER = RedisFaqRetriever()


def build_retrieval_query(state: Dict[str, Any]) -> str:
    user = (state.get("user_input") or "").strip()
    ctx = (state.get("conversation_context") or "").strip()
    if not ctx:
        return user
    if not user:
        return ctx[-500:]
    combined = f"{ctx}\n用户: {user}"
    return combined[-800:]


def source_preview_rows(hits: List[Dict[str, Any]], answer_max: int = 120) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for h in hits:
        ans = (h.get("answer") or "").strip()
        if len(ans) > answer_max:
            ans = ans[: answer_max - 1] + "…"
        rows.append(
            {
                "entryId": h.get("entryId"),
                "faqId": h.get("faqId"),
                "question": h.get("question"),
                "answerPreview": ans,
                "score": h.get("score"),
                "vectorScore": h.get("vectorScore"),
                "keywordScore": h.get("keywordScore"),
                "rerankScore": h.get("rerankScore"),
                "crossScore": h.get("crossScore"),
                "method": h.get("method") or "faq_hybrid",
            }
        )
    return rows


def hybrid_search(
    state: Dict[str, Any],
    query: str,
    *,
    retriever: RedisFaqRetriever | None = None,
    top_k: int = 5,
) -> tuple[List[Dict[str, Any]], str, str, float]:
    r = retriever or _DEFAULT_RETRIEVER
    kb = state.get("knowledge_base_id") or "default"
    min_score = float(state.get("min_score") or 0.35)
    intent = state.get("intent") or "faq"
    golden = r.golden_entry_ids(kb)
    dim = int(os.getenv("CS_FAQ_EMBED_DIM", str(getattr(r, "dimension", 256))))
    raw = r.search_top_k(kb, query, 0.0, k=max(top_k * 3, top_k))
    merged_chunks = merge_faq_chunk_hits(raw)
    ranked = rerank_hits(merged_chunks, query, intent, golden)
    ranked = cross_rerank_hits(ranked, query, dimension=dim)[:top_k]
    above = [h for h in ranked if float(h.get("score") or 0) >= min_score]
    best_q, best_a, best_score = pick_best(above or ranked[:1])
    previews = source_preview_rows(above or ranked[:top_k])
    return previews, best_q, best_a, best_score
