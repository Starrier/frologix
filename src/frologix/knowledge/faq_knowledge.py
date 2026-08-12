"""
In-process FAQ knowledge store for hybrid-qa / learning demos.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import jieba
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_lock = threading.Lock()


@dataclass
class FaqEntry:
    faq_id: str
    question: str
    answer: str
    knowledge_base_id: str = "default"


class FaqKnowledgeStore:
    def __init__(self) -> None:
        self._entries: List[FaqEntry] = []
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._matrix = None
        self._kb_id = "default"
        self._synced_at: Optional[str] = None

    def replace_all(self, knowledge_base_id: str, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        with _lock:
            entries: List[FaqEntry] = []
            for raw in items:
                q = (raw.get("question") or "").strip()
                a = (raw.get("answer") or "").strip()
                if not q or not a:
                    continue
                fid = str(raw.get("faqId") or raw.get("id") or len(entries))
                entries.append(
                    FaqEntry(
                        faq_id=fid,
                        question=q,
                        answer=a,
                        knowledge_base_id=knowledge_base_id or "default",
                    )
                )
            self._entries = entries
            self._kb_id = knowledge_base_id or "default"
            self._rebuild_index()
            from datetime import datetime

            self._synced_at = datetime.now().isoformat()
            return {
                "knowledgeBaseId": self._kb_id,
                "count": len(self._entries),
                "syncedAt": self._synced_at,
            }

    def _preprocess(self, text: str) -> str:
        if not text:
            return ""
        text = re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9\s]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return " ".join(jieba.lcut(text))

    def _rebuild_index(self) -> None:
        if not self._entries:
            self._vectorizer = None
            self._matrix = None
            return
        corpus = [
            self._preprocess(f"{e.question} {e.answer}") for e in self._entries
        ]
        self._vectorizer = TfidfVectorizer(max_features=2000, ngram_range=(1, 2))
        self._matrix = self._vectorizer.fit_transform(corpus)

    def search(
        self, question: str, knowledge_base_id: str = "default", top_k: int = 3
    ) -> Tuple[Optional[FaqEntry], float]:
        with _lock:
            if not self._entries or self._matrix is None or self._vectorizer is None:
                return None, 0.0
            if knowledge_base_id and self._kb_id != knowledge_base_id:
                return None, 0.0
            qv = self._vectorizer.transform([self._preprocess(question)])
            scores = cosine_similarity(qv, self._matrix).flatten()
            best_idx = int(scores.argmax())
            best_score = float(scores[best_idx])
            if best_score <= 0:
                return None, 0.0
            return self._entries[best_idx], best_score

    def status(self) -> Dict[str, Any]:
        with _lock:
            return {
                "knowledgeBaseId": self._kb_id,
                "count": len(self._entries),
                "indexed": self._matrix is not None,
                "syncedAt": self._synced_at,
            }


_STORE = FaqKnowledgeStore()


def get_faq_knowledge_store() -> FaqKnowledgeStore:
    return _STORE
