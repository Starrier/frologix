from frologix.agent.rec_agent import _refine_query, rec_agent_retrieve


def test_refine_query_changes_on_round():
    q0 = _refine_query("退货", "faq", 0)
    q1 = _refine_query("退货", "faq", 1)
    assert q0 == "退货"
    assert q1 != q0
    assert "说明" in q1 or "如何" in q1


def test_rec_agent_no_match_clarify(monkeypatch):
    class FakeRetriever:
        def golden_entry_ids(self, kb):
            return set()

        def search_top_k(self, kb, query, min_score, k=5):
            return []

    monkeypatch.setattr(
        "frologix.agent.rec_agent._retriever",
        FakeRetriever(),
    )
    out = rec_agent_retrieve(
        {
            "user_input": "未知问题xyz",
            "knowledge_base_id": "default",
            "min_score": 0.35,
            "clarify_count": 0,
            "intent": "faq",
            "confidence": 0.5,
        }
    )
    assert out.get("next_step") == "draft_response"
    assert out.get("clarify_count") == 1
