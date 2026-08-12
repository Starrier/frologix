from frologix.agent.grounded_gate import apply_grounded_block, should_block_auto_reply


def test_should_block_without_sources():
    assert should_block_auto_reply({"retrieval_sources": [], "min_score": 0.35})


def test_should_not_block_with_good_source():
    state = {
        "retrieval_sources": [{"score": 0.6}],
        "min_score": 0.35,
    }
    assert not should_block_auto_reply(state)


def test_apply_grounded_clarify():
    out = apply_grounded_block({"clarify_count": 0, "session_id": "s1"}, "退货多久")
    assert out.get("clarify_count") == 1
    assert "answer" in out
