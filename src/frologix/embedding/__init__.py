"""FAQ embedding providers (hash-compatible + optional semantic)."""

from frologix.embedding.hash_embed import cosine_similarity, embed_hash
from frologix.embedding.provider import embed_text, embed_texts, get_embedding_meta

__all__ = [
    "cosine_similarity",
    "embed_hash",
    "embed_text",
    "embed_texts",
    "get_embedding_meta",
]
