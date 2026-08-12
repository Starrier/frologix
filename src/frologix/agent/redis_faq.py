"""
FAQ retriever: in-memory index (learning default) + optional Redis (cs:faq:*).

Sync FAQ via FaqKnowledgeStore.replace_all / sync_faq_entries_to_retriever.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

from frologix.agent.faq_hybrid import hybrid_score, keyword_score
from frologix.embedding.provider import cosine_similarity, embed_text as embed, get_embedding_meta

try:
    import redis
except ImportError:
    redis = None  # type: ignore


class RedisFaqRetriever:
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        db: Optional[int] = None,
        key_prefix: str = "cs:faq:",
        dimension: int = 256,
    ) -> None:
        self.key_prefix = key_prefix
        meta = get_embedding_meta()
        try:
            self.dimension = int(meta.get("dimension") or dimension)
        except (TypeError, ValueError):
            self.dimension = dimension
        self._client = None
        self._memory: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._golden: Dict[str, set] = {}
        self._lock = threading.Lock()
        if redis is not None and os.getenv("CS_FAQ_REDIS_ENABLED", "false").lower() in (
            "1",
            "true",
            "yes",
            "on",
        ):
            self._client = redis.Redis(
                host=host or os.getenv("REDIS_HOST", "localhost"),
                port=int(port or os.getenv("REDIS_PORT", "6379")),
                db=int(db or os.getenv("REDIS_DB", "0")),
                password=os.getenv("REDIS_PASSWORD") or None,
                decode_responses=True,
                socket_timeout=float(os.getenv("REDIS_SOCKET_TIMEOUT", "3")),
            )

    def replace_memory(
        self, knowledge_base_id: str, items: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Replace in-memory FAQ vectors for a knowledge base (learning / demo)."""
        kb = knowledge_base_id or "default"
        bucket: Dict[str, Dict[str, Any]] = {}
        for raw in items:
            q = (raw.get("question") or "").strip()
            a = (raw.get("answer") or raw.get("fullAnswer") or "").strip()
            if not q or not a:
                continue
            eid = str(raw.get("faqId") or raw.get("id") or raw.get("entryId") or len(bucket))
            bucket[eid] = {
                "entryId": eid,
                "faqId": eid,
                "question": q,
                "answer": a,
                "fullAnswer": a,
                "vector": embed(q, self.dimension),
            }
        with self._lock:
            self._memory[kb] = bucket
        return {"knowledgeBaseId": kb, "count": len(bucket), "backend": "memory"}

    def golden_entry_ids(self, knowledge_base_id: str) -> set:
        kb = knowledge_base_id or "default"
        with self._lock:
            local = set(self._golden.get(kb) or set())
        if self._client is None:
            return local
        try:
            key = f"{self.key_prefix}golden:{kb}"
            members = self._client.smembers(key) or set()
            return local | {m for m in members if m and m != "__init__"}
        except Exception:
            return local

    def ping(self) -> bool:
        with self._lock:
            if any(self._memory.values()):
                return True
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except Exception:
            return False

    def search_top_k(
        self,
        knowledge_base_id: str,
        question: str,
        min_score: float = 0.35,
        k: int = 5,
    ) -> List[Dict[str, Any]]:
        hits = self._scan_hybrid(knowledge_base_id, question)
        if not hits:
            return []
        ranked = sorted(hits, key=lambda h: float(h.get("score") or 0), reverse=True)
        top = ranked[: max(1, k)]
        return [h for h in top if float(h.get("score") or 0) >= min_score]

    def search(
        self, knowledge_base_id: str, question: str, min_score: float = 0.35
    ) -> Tuple[Optional[str], Optional[str], float]:
        top = self.search_top_k(knowledge_base_id, question, min_score, k=1)
        if not top:
            hits = self._scan_hybrid(knowledge_base_id, question)
            best_score = max((float(h.get("score") or 0) for h in hits), default=0.0)
            return None, None, best_score
        best = top[0]
        return best.get("question"), best.get("answer"), float(best.get("score") or 0)

    def _scan_memory(self, knowledge_base_id: str, question: str) -> List[Dict[str, Any]]:
        kb = knowledge_base_id or "default"
        with self._lock:
            bucket = dict(self._memory.get(kb) or {})
        if not bucket or not (question or "").strip():
            return []
        query_vec = embed(question, self.dimension)
        hits: List[Dict[str, Any]] = []
        for eid, row in bucket.items():
            faq_q = row.get("question") or ""
            faq_a = row.get("fullAnswer") or row.get("answer") or ""
            stored_vec = row.get("vector") or []
            vec_s = cosine_similarity(query_vec, stored_vec)
            kw_s = keyword_score(question, faq_q, faq_a)
            score = hybrid_score(vec_s, kw_s)
            hits.append(
                {
                    "entryId": eid,
                    "faqId": row.get("faqId") or eid,
                    "question": faq_q,
                    "answer": faq_a,
                    "fullAnswer": faq_a,
                    "vectorScore": round(vec_s, 4),
                    "keywordScore": round(kw_s, 4),
                    "score": round(score, 4),
                    "method": "faq_hybrid_memory",
                }
            )
        return hits

    def _scan_redis(self, knowledge_base_id: str, question: str) -> List[Dict[str, Any]]:
        if self._client is None or not (question or "").strip():
            return []
        kb = knowledge_base_id or "default"
        try:
            index_key = f"{self.key_prefix}index:{kb}"
            entry_ids = self._client.smembers(index_key) or []
        except Exception:
            return []
        if not entry_ids:
            return []
        query_vec = embed(question, self.dimension)
        hits: List[Dict[str, Any]] = []
        for eid in entry_ids:
            if eid == "__init__":
                continue
            try:
                vec_raw = self._client.get(f"{self.key_prefix}vector:{kb}:{eid}")
                data_raw = self._client.get(f"{self.key_prefix}data:{kb}:{eid}")
                if not vec_raw or not data_raw:
                    continue
                stored = json.loads(vec_raw)
                if not isinstance(stored, list):
                    continue
                stored_vec = [float(x) for x in stored]
                payload = json.loads(data_raw)
                faq_q = payload.get("question") or ""
                full_a = payload.get("fullAnswer") or ""
                faq_a = full_a if full_a else (payload.get("answer") or "")
                vec_s = cosine_similarity(query_vec, stored_vec)
                kw_s = keyword_score(question, faq_q, faq_a)
                score = hybrid_score(vec_s, kw_s)
                hits.append(
                    {
                        "entryId": eid,
                        "faqId": payload.get("faqId"),
                        "question": faq_q,
                        "answer": faq_a,
                        "fullAnswer": full_a or faq_a,
                        "vectorScore": round(vec_s, 4),
                        "keywordScore": round(kw_s, 4),
                        "score": round(score, 4),
                        "method": "faq_hybrid",
                    }
                )
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
        return hits

    def _scan_hybrid(
        self, knowledge_base_id: str, question: str
    ) -> List[Dict[str, Any]]:
        mem = self._scan_memory(knowledge_base_id, question)
        if mem:
            return mem
        return self._scan_redis(knowledge_base_id, question)


_SHARED_RETRIEVER: Optional[RedisFaqRetriever] = None
_SHARED_LOCK = threading.Lock()


def get_shared_retriever() -> RedisFaqRetriever:
    global _SHARED_RETRIEVER
    with _SHARED_LOCK:
        if _SHARED_RETRIEVER is None:
            _SHARED_RETRIEVER = RedisFaqRetriever()
        return _SHARED_RETRIEVER


def sync_faq_entries_to_retriever(
    knowledge_base_id: str, items: List[Dict[str, Any]]
) -> Dict[str, Any]:
    return get_shared_retriever().replace_memory(knowledge_base_id, items)
