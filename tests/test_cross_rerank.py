from frologix.agent.cross_rerank import cross_rerank_hits, merge_faq_chunk_hits


def test_merge_faq_chunk_hits_keeps_best():
    hits = [
        {"faqId": 1, "score": 0.4, "answer": "part1", "fullAnswer": "part1 part2"},
        {"faqId": 1, "score": 0.6, "answer": "part2", "fullAnswer": "part1 part2"},
    ]
    merged = merge_faq_chunk_hits(hits)
    assert len(merged) == 1
    assert merged[0]["answer"] == "part1 part2"


def test_cross_rerank_preserves_order_when_disabled(monkeypatch):
    monkeypatch.setenv("CS_REC_AGENT_CROSS_RERANK", "false")
    hits = [{"score": 0.5, "question": "a", "answer": "b"}]
    out = cross_rerank_hits(hits, "test")
    assert out[0]["score"] == 0.5
