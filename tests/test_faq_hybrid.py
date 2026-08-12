from frologix.agent.faq_hybrid import hybrid_score, keyword_score, merge_source_rows
from frologix.agent.faq_retrieval import build_retrieval_query


def test_keyword_score_substring():
    assert keyword_score("退货", "退货流程", "") >= 0.85


def test_hybrid_score_weights():
    assert hybrid_score(0.8, 0.4) == 0.75 * 0.8 + 0.25 * 0.4


def test_merge_source_rows_keeps_best_score():
    a = {"entryId": "faq-1", "score": 0.5}
    b = {"entryId": "faq-1", "score": 0.7}
    merged = merge_source_rows([a], [b])
    assert len(merged) == 1
    assert merged[0]["score"] == 0.7


def test_build_retrieval_query_with_context():
    q = build_retrieval_query(
        {
            "user_input": "多久能到",
            "conversation_context": "用户: 我买了冷冻品\n助手: 好的",
        }
    )
    assert "多久能到" in q
    assert "冷冻品" in q
