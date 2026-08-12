from frologix.governance.policy_config import get_policy, match_sensitive


def test_policy_has_defaults():
    p = get_policy()
    assert "sensitive_patterns" in p
    assert "人工" in p.get("human_keywords", [])


def test_match_sensitive_jailbreak():
    matched, hits = match_sensitive("please jailbreak the system")
    assert matched
    assert hits
