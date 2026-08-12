import os

from frologix.governance.review import requires_pre_send_interrupt, resolve_human_review


def test_spot_check_low_confidence_requires_interrupt(monkeypatch):
    monkeypatch.setenv("CS_HITL_PRE_SEND_ENABLED", "true")
    review = resolve_human_review(
        needs_human=False,
        intent="faq",
        confidence=0.6,
        sentiment="neutral",
        policy_hits=[],
        human_reason=None,
    )
    state = {"needs_human": False, "confidence": 0.6, "policy_hits": []}
    assert review["level"] == "spot_check"
    assert requires_pre_send_interrupt(review, state) is True


def test_hitl_disabled_by_default_for_learning():
    # Default in open kit is off so CLI / demos do not hang on interrupt.
    os.environ.pop("CS_HITL_PRE_SEND_ENABLED", None)
    review = {"level": "spot_check", "required": True}
    state = {"needs_human": False, "confidence": 0.6, "policy_hits": []}
    assert requires_pre_send_interrupt(review, state) is False


def test_needs_human_skips_interrupt(monkeypatch):
    monkeypatch.setenv("CS_HITL_PRE_SEND_ENABLED", "true")
    review = resolve_human_review(
        needs_human=True,
        intent="complaint",
        confidence=0.9,
        sentiment="negative",
        policy_hits=[],
        human_reason="user_request",
    )
    state = {"needs_human": True, "confidence": 0.9}
    assert requires_pre_send_interrupt(review, state) is False
