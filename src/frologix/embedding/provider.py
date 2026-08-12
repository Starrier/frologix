"""
客服 FAQ 向量：hash（默认，零依赖）或 semantic（SentenceTransformer，可选）。

环境变量 CS_EMBEDDING_PROVIDER=hash|semantic
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any, Dict, List, Optional

from frologix.embedding.hash_embed import cosine_similarity, embed_hash

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_semantic_model: Any = None
_meta_cache: Optional[Dict[str, Any]] = None

DEFAULT_SEMANTIC_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


def embedding_provider() -> str:
    return (
        os.getenv("CS_EMBEDDING_PROVIDER") or os.getenv("CS_VECTOR_PROVIDER") or "hash"
    ).strip().lower()


def _resolve_semantic_model() -> str:
    return (os.getenv("CS_EMBEDDING_MODEL") or DEFAULT_SEMANTIC_MODEL).strip()


class _SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        sample = self._model.encode(["dim"], normalize_embeddings=True)
        self.embedding_dimension = int(len(sample[0]))

    def batch_generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        vectors = self._model.encode(list(texts), normalize_embeddings=True)
        return [v.tolist() for v in vectors]


def _load_semantic():
    global _semantic_model, _meta_cache
    with _lock:
        if _semantic_model is not None:
            return _semantic_model
        try:
            model_name = _resolve_semantic_model()
            _semantic_model = _SentenceTransformerEmbedder(model_name)
            _meta_cache = {
                "provider": "semantic",
                "model": model_name,
                "dimension": _semantic_model.embedding_dimension,
            }
            logger.info(
                "语义 Embedding 已加载 model=%s dim=%s",
                model_name,
                _semantic_model.embedding_dimension,
            )
        except Exception as e:
            logger.warning("语义 Embedding 加载失败，回退 hash: %s", e)
            _semantic_model = None
            _meta_cache = {
                "provider": "hash",
                "model": "java_hash_bucket",
                "dimension": int(os.getenv("CS_VECTOR_DIMENSION", "256")),
                "fallbackReason": str(e),
            }
        return _semantic_model


def get_embedding_meta() -> Dict[str, Any]:
    if embedding_provider() == "semantic":
        _load_semantic()
        if _meta_cache:
            return dict(_meta_cache)
    dim = int(os.getenv("CS_VECTOR_DIMENSION", "256"))
    return {"provider": "hash", "model": "java_hash_bucket", "dimension": dim}


def embed_text(text: str, dimension: Optional[int] = None) -> List[float]:
    batch = embed_texts([text], dimension=dimension)
    return batch[0] if batch else []


def embed_texts(texts: List[str], dimension: Optional[int] = None) -> List[List[float]]:
    if not texts:
        return []
    provider = embedding_provider()
    if provider == "semantic":
        svc = _load_semantic()
        if svc is not None:
            return svc.batch_generate_embeddings(texts)
    dim = dimension or int(os.getenv("CS_VECTOR_DIMENSION", "256"))
    return [embed_hash(t, dim) for t in texts]


def embed(text: str, dimension: int = 256) -> List[float]:
    return embed_text(text, dimension=dimension)


def cosine(a: List[float], b: List[float]) -> float:
    return cosine_similarity(a, b)
