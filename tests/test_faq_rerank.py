from frologix.agent.faq_rerank import rerank_hits


def test_rerank_golden_and_exact_boost():
    hits = [
        {"entryId": "faq-1", "question": "配送多久", "score": 0.5},
        {"entryId": "faq-2", "question": "退货流程", "score": 0.48},
    ]
    ranked = rerank_hits(hits, "退货", intent="complaint", golden_entry_ids={"faq-2"})
    assert ranked[0]["entryId"] == "faq-2"
    assert float(ranked[0]["score"]) > 0.48
