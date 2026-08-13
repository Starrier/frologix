from frologix.agent.nodes import entry_guard
from frologix.agent.text_normalize import normalize_user_text


def test_normalize_collapses_whitespace():
    # NFKC 会将全角「？」收成半角「?」；意图规则同时识别两者
    assert normalize_user_text("配送  多久\n能到？") == "配送 多久 能到?"


def test_entry_guard_writes_normalized_input():
    out = entry_guard(
        {
            "user_input": "　怎么退款？  ",
            "policy_hits": [],
        }
    )
    # 「退款」命中 human_keywords → handoff，但仍应先归一
    assert out["user_input"] == "怎么退款?"
    assert out["next_step"] == "human_handoff"
