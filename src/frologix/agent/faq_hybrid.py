"""FAQ 混合检索：向量相似度 + 关键词重叠（与 BFF LocalFaqAnswerService 规则对齐）。"""

from __future__ import annotations

import re
from typing import Iterable, Set


def _normalize(text: str) -> str:
    return (text or "").lower().strip()


def _words(text: str) -> Set[str]:
    if not text:
        return set()
    parts = re.split(r"[\s，,。；;？?！!、]+", text)
    return {p.strip() for p in parts if len(p.strip()) >= 2}


def keyword_score(query: str, faq_question: str, faq_answer: str) -> float:
    user_q = _normalize(query)
    fq = _normalize(faq_question)
    fa = _normalize(faq_answer or "")
    if not user_q:
        return 0.0
    if fq and (user_q in fq or fq in user_q):
        return 0.85
    u_words = _words(user_q)
    q_words = _words(f"{faq_question} {faq_answer}")
    if not q_words:
        return 0.0
    hit = sum(1 for w in u_words if w in q_words)
    return hit / max(len(q_words), 1)


def hybrid_score(vector_score: float, keyword_score_val: float) -> float:
    return 0.75 * vector_score + 0.25 * min(max(keyword_score_val, 0.0), 1.0)


def merge_source_rows(existing: Iterable[dict], new_rows: Iterable[dict]) -> list:
    """按 entryId 去重，保留更高 hybrid score。"""
    by_id: dict = {}
    for row in list(existing) + list(new_rows):
        eid = row.get("entryId") or row.get("entry_id")
        if not eid:
            continue
        prev = by_id.get(eid)
        if prev is None or float(row.get("score") or 0) > float(prev.get("score") or 0):
            by_id[eid] = row
    return sorted(by_id.values(), key=lambda r: float(r.get("score") or 0), reverse=True)
