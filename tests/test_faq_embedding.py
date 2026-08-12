"""与 Java FaqTextEmbeddingService 向量一致性（抽样）。"""

from frologix.embedding.hash_embed import cosine_similarity, embed_hash, java_string_hash_code


def test_java_hash_code_ascii():
    # Java "test".hashCode() == 3556498
    assert java_string_hash_code("test") == 3556498


def test_embed_deterministic():
    a = embed_hash("如何退换货", 256)
    b = embed_hash("如何退换货", 256)
    assert len(a) == 256
    assert cosine_similarity(a, b) == 1.0


def test_embed_different_questions():
    a = embed_hash("配送多久", 256)
    b = embed_hash("如何退款", 256)
    assert cosine_similarity(a, b) < 0.99
