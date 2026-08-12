"""TopK 启发式重排：精确匹配、意图词、Golden FAQ 加权。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set


GOLDEN_BOOST = 0.08
EXACT_MATCH_BOOST = 0.12
INTENT_KEYWORD_BOOST = 0.05

_INTENT_TERMS: Dict[str, List[str]] = {
    "order_query": ["订单", "下单", "购买", "支付"],
    "delivery": ["配送", "物流", "发货", "到货", "时效"],
    "complaint": ["退款", "退货", "投诉", "赔偿"],
    "faq": ["如何", "怎么", "什么", "能否"],
}


def rerank_hits(
    hits: List[Dict[str, Any]],
    query: str,
    intent: Optional[str] = None,
    golden_entry_ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    if not hits:
        return []
    golden = golden_entry_ids or set()
    q_norm = (query or "").strip().lower()
    terms = _INTENT_TERMS.get(intent or "", [])

    scored: List[Dict[str, Any]] = []
    for h in hits:
        base = float(h.get("score") or 0)
        bonus = 0.0
        faq_q = (h.get("question") or "").strip().lower()
        eid = h.get("entryId") or h.get("entry_id") or ""

        if eid in golden:
            bonus += GOLDEN_BOOST
        if q_norm and faq_q and (q_norm == faq_q or q_norm in faq_q or faq_q in q_norm):
            bonus += EXACT_MATCH_BOOST
        if terms and any(t in q_norm or t in faq_q for t in terms):
            bonus += INTENT_KEYWORD_BOOST

        row = dict(h)
        row["rerankScore"] = round(base + bonus, 4)
        row["score"] = row["rerankScore"]
        scored.append(row)

    return sorted(scored, key=lambda x: float(x.get("score") or 0), reverse=True)


def pick_best(hits: List[Dict[str, Any]]) -> tuple[str, str, float]:
    if not hits:
        return "", "", 0.0
    top = hits[0]
    return (
        str(top.get("question") or ""),
        str(top.get("answer") or ""),
        float(top.get("score") or 0),
    )
