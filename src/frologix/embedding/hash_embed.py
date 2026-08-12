"""
与常见 Java String.hashCode + floorMod 桶向量对齐的本地算法（学习/联调用）。
不依赖外部模型；需要语义向量时设置 CS_EMBEDDING_PROVIDER=semantic。
"""

from __future__ import annotations

import math
from typing import List


def java_string_hash_code(text: str) -> int:
    """等价于 Java String.hashCode()（32 位有符号整数）。"""
    h = 0
    for ch in text:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    if h >= 0x80000000:
        h -= 0x100000000
    return h


def floor_mod(x: int, mod: int) -> int:
    if mod <= 0:
        return 0
    return ((x % mod) + mod) % mod


def tokenize(text: str) -> List[str]:
    normalized = (text or "").lower().strip()
    tokens: List[str] = []
    buf: List[str] = []
    for ch in normalized:
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff":
            buf.append(ch)
        elif buf:
            t = "".join(buf)
            buf.clear()
            if len(t) >= 2:
                tokens.append(t)
    if buf:
        t = "".join(buf)
        if len(t) >= 2:
            tokens.append(t)
    return tokens


def embed_hash(text: str, dimension: int = 256) -> List[float]:
    if not text or dimension <= 0:
        return [0.0] * max(dimension, 0)
    vector = [0.0] * dimension
    for token in tokenize(text):
        bucket = floor_mod(java_string_hash_code(token), dimension)
        vector[bucket] += 1.0
    norm = math.sqrt(sum(v * v for v in vector))
    if norm > 0:
        vector = [v / norm for v in vector]
    return vector


def embed(text: str, dimension: int = 256) -> List[float]:
    try:
        from frologix.embedding.provider import embed_text

        return embed_text(text, dimension=dimension)
    except Exception:
        return embed_hash(text, dimension)


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
